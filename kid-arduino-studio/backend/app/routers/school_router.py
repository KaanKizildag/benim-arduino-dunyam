"""
School administration endpoints (school_admin & school_staff) for managing
users, classes, teacher/student/parent mappings, and institution audit logs.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, require_role
from app.db.models import Classroom, ClassStudent, ClassTeacher, Institution, ParentStudent, User
from app.db.session import get_db
from app.repositories.ai_logs_repo import get_ai_logs
from app.repositories.scoped_repo import ScopedRepository, get_scoped_repo
from app.services.audit_service import list_audit_logs_for_actor, record_audit_event

router = APIRouter(tags=["school"])


class CreateUserRequest(BaseModel):
    role: str = Field(..., description="teacher | student | parent | school_staff | school_admin")
    display_name: str
    username: Optional[str] = None
    email: Optional[str] = None
    password: Optional[str] = None
    pin: Optional[str] = None
    avatar: str = "🤖"


class CreateClassRequest(BaseModel):
    name: str
    grade_level: Optional[str] = None


class AssignClassMemberRequest(BaseModel):
    user_id: str


class ParentLinkRequest(BaseModel):
    parent_id: str
    student_id: str
    relation_label: str = "Veli"


class UpdateInstitutionSettingsRequest(BaseModel):
    name: str


def _client_ip(request: Request) -> Optional[str]:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


@router.get("/api/school/users")
def list_school_users_endpoint(
    role: Optional[str] = None,
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("school_admin", "school_staff")),
):
    stmt = select(User).where(User.institution_id == repo.inst_id).order_by(User.created_at.desc())
    if role:
        stmt = stmt.where(User.role == role)
    users = repo.db.execute(stmt).scalars().all()
    return [
        {
            "id": u.id,
            "role": u.role,
            "username": u.username,
            "email": u.email if u.role != "student" else None,
            "display_name": u.display_name,
            "avatar": u.avatar,
            "is_active": u.is_active,
            "created_at": u.created_at.isoformat() if u.created_at else "",
        }
        for u in users
    ]


@router.post("/api/school/users")
def create_school_user_endpoint(
    req: CreateUserRequest,
    request: Request,
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("school_admin", "school_staff")),
):
    u = repo.create_institution_user(
        role=req.role,
        display_name=req.display_name,
        username=req.username,
        email=req.email,
        password=req.password,
        pin=req.pin,
        avatar=req.avatar,
        ip_address=_client_ip(request),
    )
    return {
        "id": u.id,
        "role": u.role,
        "username": u.username,
        "email": u.email,
        "display_name": u.display_name,
        "avatar": u.avatar,
        "institution_id": u.institution_id,
    }


@router.delete("/api/school/users/{user_id}")
def delete_school_user_endpoint(
    user_id: str,
    request: Request,
    repo: ScopedRepository = Depends(get_scoped_repo),
    actor: User = Depends(require_role("school_admin", "school_staff")),
):
    target = repo.get_institution_user_or_404(user_id)
    if target.id == actor.id:
        raise HTTPException(status_code=400, detail="Kendi hesabınızı silemezsiniz.")
    if target.role == "school_admin" and actor.role != "school_admin":
        raise HTTPException(status_code=403, detail="Müdür hesabını yalnızca müdür silebilir.")

    repo.db.delete(target)
    record_audit_event(
        db=repo.db,
        action="user.delete",
        actor=actor,
        target_type="user",
        target_id=user_id,
        metadata={"role": target.role, "status": "deleted"},
        ip_address=_client_ip(request),
    )
    repo.db.commit()
    return {"deleted": True, "id": user_id}


@router.patch("/api/school/institution")
def update_school_institution_endpoint(
    req: UpdateInstitutionSettingsRequest,
    request: Request,
    repo: ScopedRepository = Depends(get_scoped_repo),
    # Dikkat: school_staff kurum ayarlarını değiştiremez, yalnız school_admin!
    actor: User = Depends(require_role("school_admin")),
):
    inst = repo.db.get(Institution, repo.inst_id)
    if not inst:
        raise HTTPException(status_code=404, detail="Kurum bulunamadı.")
    clean_name = req.name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Kurum adı boş olamaz.")
    inst.name = clean_name
    record_audit_event(
        db=repo.db,
        action="institution.update_settings",
        actor=actor,
        target_type="institution",
        target_id=inst.id,
        metadata={"status": "updated"},
        ip_address=_client_ip(request),
    )
    repo.db.commit()
    return {"id": inst.id, "name": inst.name, "status": inst.status}


@router.get("/api/school/classes")
def list_school_classes_endpoint(
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("school_admin", "school_staff")),
):
    classes = repo.db.execute(
        select(Classroom).where(Classroom.institution_id == repo.inst_id).order_by(Classroom.created_at.desc())
    ).scalars().all()

    result = []
    for c in classes:
        teachers = repo.db.execute(
            select(User.id, User.display_name)
            .join(ClassTeacher, ClassTeacher.teacher_id == User.id)
            .where(ClassTeacher.institution_id == repo.inst_id, ClassTeacher.class_id == c.id)
        ).all()
        students = repo.db.execute(
            select(User.id, User.display_name, User.avatar)
            .join(ClassStudent, ClassStudent.student_id == User.id)
            .where(ClassStudent.institution_id == repo.inst_id, ClassStudent.class_id == c.id)
        ).all()
        result.append(
            {
                "id": c.id,
                "name": c.name,
                "grade_level": c.grade_level,
                "join_code": c.join_code,
                "is_active": c.is_active,
                "teachers": [{"id": tid, "display_name": tname} for tid, tname in teachers],
                "students": [{"id": sid, "display_name": sname, "avatar": sav} for sid, sname, sav in students],
            }
        )
    return result


@router.post("/api/school/classes")
def create_school_class_endpoint(
    req: CreateClassRequest,
    request: Request,
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("school_admin", "school_staff")),
):
    cls = repo.create_classroom(name=req.name, grade_level=req.grade_level, ip_address=_client_ip(request))
    return {
        "id": cls.id,
        "name": cls.name,
        "grade_level": cls.grade_level,
        "join_code": cls.join_code,
        "is_active": cls.is_active,
    }


@router.post("/api/school/classes/{class_id}/teachers")
def assign_teacher_to_class_endpoint(
    class_id: str,
    req: AssignClassMemberRequest,
    request: Request,
    repo: ScopedRepository = Depends(get_scoped_repo),
    actor: User = Depends(require_role("school_admin", "school_staff")),
):
    cls = repo.get_accessible_class_or_404(class_id)
    teacher = repo.get_institution_user_or_404(req.user_id)
    if teacher.role != "teacher":
        raise HTTPException(status_code=400, detail="Seçilen kullanıcı öğretmen rolünde değil.")

    existing = repo.db.execute(
        select(ClassTeacher).where(
            ClassTeacher.institution_id == repo.inst_id,
            ClassTeacher.class_id == cls.id,
            ClassTeacher.teacher_id == teacher.id,
        )
    ).scalar_one_or_none()
    if not existing:
        repo.db.add(ClassTeacher(institution_id=repo.inst_id, class_id=cls.id, teacher_id=teacher.id))
        record_audit_event(
            db=repo.db,
            action="class.assign_teacher",
            actor=actor,
            target_type="class",
            target_id=cls.id,
            metadata={"status": "assigned"},
            ip_address=_client_ip(request),
        )
        repo.db.commit()
    return {"assigned": True, "class_id": cls.id, "teacher_id": teacher.id}


@router.delete("/api/school/classes/{class_id}/teachers/{teacher_id}")
def unassign_teacher_from_class_endpoint(
    class_id: str,
    teacher_id: str,
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("school_admin", "school_staff")),
):
    cls = repo.get_accessible_class_or_404(class_id)
    repo.get_institution_user_or_404(teacher_id)
    repo.db.execute(
        delete(ClassTeacher).where(
            ClassTeacher.institution_id == repo.inst_id,
            ClassTeacher.class_id == cls.id,
            ClassTeacher.teacher_id == teacher_id,
        )
    )
    repo.db.commit()
    return {"unassigned": True}


@router.post("/api/school/classes/{class_id}/students")
def assign_student_to_class_endpoint(
    class_id: str,
    req: AssignClassMemberRequest,
    request: Request,
    repo: ScopedRepository = Depends(get_scoped_repo),
    actor: User = Depends(require_role("school_admin", "school_staff")),
):
    cls = repo.get_accessible_class_or_404(class_id)
    student = repo.get_institution_user_or_404(req.user_id)
    if student.role != "student":
        raise HTTPException(status_code=400, detail="Seçilen kullanıcı öğrenci rolünde değil.")

    existing = repo.db.execute(
        select(ClassStudent).where(
            ClassStudent.institution_id == repo.inst_id,
            ClassStudent.class_id == cls.id,
            ClassStudent.student_id == student.id,
        )
    ).scalar_one_or_none()
    if not existing:
        repo.db.add(ClassStudent(institution_id=repo.inst_id, class_id=cls.id, student_id=student.id))
        record_audit_event(
            db=repo.db,
            action="class.assign_student",
            actor=actor,
            target_type="class",
            target_id=cls.id,
            metadata={"status": "assigned"},
            ip_address=_client_ip(request),
        )
        repo.db.commit()
    return {"assigned": True, "class_id": cls.id, "student_id": student.id}


@router.delete("/api/school/classes/{class_id}/students/{student_id}")
def unassign_student_from_class_endpoint(
    class_id: str,
    student_id: str,
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("school_admin", "school_staff")),
):
    cls = repo.get_accessible_class_or_404(class_id)
    repo.get_institution_user_or_404(student_id)
    repo.db.execute(
        delete(ClassStudent).where(
            ClassStudent.institution_id == repo.inst_id,
            ClassStudent.class_id == cls.id,
            ClassStudent.student_id == student_id,
        )
    )
    repo.db.commit()
    return {"unassigned": True}


@router.get("/api/school/parent-links")
def list_parent_links_endpoint(
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("school_admin", "school_staff")),
):
    links = repo.db.execute(
        select(ParentStudent).where(ParentStudent.institution_id == repo.inst_id)
    ).scalars().all()
    out = []
    for lnk in links:
        p = repo.db.get(User, lnk.parent_id)
        s = repo.db.get(User, lnk.student_id)
        out.append(
            {
                "id": lnk.id,
                "parent_id": lnk.parent_id,
                "parent_name": p.display_name if p else "",
                "student_id": lnk.student_id,
                "student_name": s.display_name if s else "",
                "relation_label": lnk.relation_label,
            }
        )
    return out


@router.post("/api/school/parent-links")
def create_parent_link_endpoint(
    req: ParentLinkRequest,
    request: Request,
    repo: ScopedRepository = Depends(get_scoped_repo),
    actor: User = Depends(require_role("school_admin", "school_staff")),
):
    parent = repo.get_institution_user_or_404(req.parent_id)
    student = repo.get_institution_user_or_404(req.student_id)
    if parent.role != "parent":
        raise HTTPException(status_code=400, detail="Seçilen kullanıcı veli rolünde değil.")
    if student.role != "student":
        raise HTTPException(status_code=400, detail="Seçilen kullanıcı öğrenci rolünde değil.")

    existing = repo.db.execute(
        select(ParentStudent).where(
            ParentStudent.institution_id == repo.inst_id,
            ParentStudent.parent_id == parent.id,
            ParentStudent.student_id == student.id,
        )
    ).scalar_one_or_none()
    if existing:
        return {"id": existing.id, "parent_id": parent.id, "student_id": student.id}

    lnk = ParentStudent(
        institution_id=repo.inst_id,
        parent_id=parent.id,
        student_id=student.id,
        relation_label=req.relation_label or "Veli",
    )
    repo.db.add(lnk)
    repo.db.flush()
    record_audit_event(
        db=repo.db,
        action="parent.link_student",
        actor=actor,
        target_type="parent_student",
        target_id=lnk.id,
        metadata={"status": "linked"},
        ip_address=_client_ip(request),
    )
    repo.db.commit()
    return {"id": lnk.id, "parent_id": parent.id, "student_id": student.id}


@router.delete("/api/school/parent-links/{link_id}")
def delete_parent_link_endpoint(
    link_id: str,
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("school_admin", "school_staff")),
):
    lnk = repo.db.execute(
        select(ParentStudent).where(
            ParentStudent.id == link_id,
            ParentStudent.institution_id == repo.inst_id,
        )
    ).scalar_one_or_none()
    if not lnk:
        raise HTTPException(status_code=404, detail="Eşleştirme bulunamadı.")
    repo.db.delete(lnk)
    repo.db.commit()
    return {"deleted": True}


@router.get("/api/audit-logs")
def get_audit_logs_endpoint(
    actor: User = Depends(require_role("super_admin", "school_admin", "school_staff")),
    db: Session = Depends(get_db),
):
    return list_audit_logs_for_actor(db, actor)


@router.get("/api/school/ai-logs")
def get_school_ai_logs_endpoint(
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("school_admin")),
):
    return get_ai_logs(institution_id=repo.inst_id, redact_prompts=False, db=repo.db)
