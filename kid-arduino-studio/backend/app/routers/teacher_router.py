"""
Teacher & classroom operational endpoints: assigned classes, students, PIN reset,
join-code rotation, class inventory management, and project approval.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.auth.deps import require_role
from app.db.models import Classroom, ClassStudent, ClassTeacher, User
from app.repositories.scoped_repo import ScopedRepository, get_scoped_repo
from app.services.auth_service import reset_student_pin_for_actor
from sqlalchemy import select

router = APIRouter(tags=["teacher"])


class ResetPinRequest(BaseModel):
    new_pin: Optional[str] = Field(default=None, description="Opsiyonel 4-6 haneli yeni PIN; boşsa otomatik 4 haneli üretilir")


class InventoryItemPayload(BaseModel):
    component_key: str
    quantity: int = 1


class UpdateInventoryRequest(BaseModel):
    items: List[InventoryItemPayload]


class ApproveProjectRequest(BaseModel):
    teacher_note: Optional[str] = None


def _client_ip(request: Request) -> Optional[str]:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


@router.get("/api/teacher/classes")
def list_teacher_classes_endpoint(
    repo: ScopedRepository = Depends(get_scoped_repo),
    actor: User = Depends(require_role("teacher", "school_admin", "school_staff")),
):
    stmt = select(Classroom).where(Classroom.institution_id == repo.inst_id)
    if actor.role == "teacher":
        assigned_ids = repo.get_teacher_assigned_class_ids()
        if not assigned_ids:
            return []
        stmt = stmt.where(Classroom.id.in_(assigned_ids))
    classes = repo.db.execute(stmt.order_by(Classroom.name.asc())).scalars().all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "grade_level": c.grade_level,
            "join_code": c.join_code,
            "is_active": c.is_active,
        }
        for c in classes
    ]


@router.get("/api/teacher/classes/{class_id}/students")
def list_class_students_endpoint(
    class_id: str,
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("teacher", "school_admin", "school_staff")),
):
    cls = repo.get_accessible_class_or_404(class_id)
    students = repo.db.execute(
        select(User)
        .join(ClassStudent, ClassStudent.student_id == User.id)
        .where(
            ClassStudent.institution_id == repo.inst_id,
            ClassStudent.class_id == cls.id,
            User.role == "student",
        )
        .order_by(User.display_name.asc())
    ).scalars().all()
    return [
        {
            "id": s.id,
            "display_name": s.display_name,
            "avatar": s.avatar,
            "is_active": s.is_active,
            "has_active_consent": repo.has_active_parent_consent(s.id),
        }
        for s in students
    ]


@router.post("/api/teacher/students/{student_id}/reset-pin")
def reset_student_pin_endpoint(
    student_id: str,
    request: Request,
    req: Optional[ResetPinRequest] = None,
    repo: ScopedRepository = Depends(get_scoped_repo),
    actor: User = Depends(require_role("teacher", "school_admin", "school_staff")),
):
    student = repo.get_accessible_student_or_404(student_id)
    new_pin = reset_student_pin_for_actor(
        db=repo.db,
        actor=actor,
        student=student,
        explicit_pin=req.new_pin if req else None,
        ip_address=_client_ip(request),
    )
    return {
        "student_id": student.id,
        "display_name": student.display_name,
        "new_pin": new_pin,
    }


@router.post("/api/teacher/classes/{class_id}/regenerate-code")
def regenerate_join_code_endpoint(
    class_id: str,
    request: Request,
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("teacher", "school_admin", "school_staff")),
):
    cls = repo.regenerate_class_join_code(class_id, ip_address=_client_ip(request))
    return {"class_id": cls.id, "join_code": cls.join_code}


@router.get("/api/classes/{class_id}/inventory")
def get_class_inventory_endpoint(
    class_id: str,
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("student", "teacher", "school_admin", "school_staff")),
):
    return {"class_id": class_id, "items": repo.get_class_inventory(class_id)}


@router.put("/api/classes/{class_id}/inventory")
def update_class_inventory_endpoint(
    class_id: str,
    req: UpdateInventoryRequest,
    request: Request,
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("teacher", "school_admin", "school_staff")),
):
    updated = repo.replace_class_inventory(
        class_id=class_id,
        items=[item.model_dump() for item in req.items],
        ip_address=_client_ip(request),
    )
    return {"class_id": class_id, "items": updated}


@router.get("/api/student/my-inventory")
def get_student_inventory_endpoint(
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("student")),
):
    return {"inventory": repo.get_student_active_inventory_keys()}


@router.post("/api/projects/{project_id}/submit")
def submit_project_endpoint(
    project_id: str,
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("student")),
):
    return repo.submit_project(project_id)


@router.post("/api/projects/{project_id}/approve")
def approve_project_endpoint(
    project_id: str,
    request: Request,
    req: Optional[ApproveProjectRequest] = None,
    repo: ScopedRepository = Depends(get_scoped_repo),
    _actor: User = Depends(require_role("teacher", "school_admin", "school_staff")),
):
    return repo.approve_project(
        project_id=project_id,
        teacher_note=req.teacher_note if req else None,
        ip_address=_client_ip(request),
    )
