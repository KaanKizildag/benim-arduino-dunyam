"""
Repository for managing Arduino projects in SQLite with institution & ownership scoping.
"""

import json
import time
import uuid
from typing import List, Optional

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.models import Classroom, ClassStudent, ClassTeacher, ParentStudent, Project, User
from app.db.session import get_session_local, init_db
from flow_service import legacy_akis_to_diyagram
from schemas import ProjeTasarimi, SavedProjectEntry


def project_row_to_entry(row: Project, owner_name: Optional[str] = None) -> SavedProjectEntry:
    raw_proj = json.loads(row.project_json)
    proj = ProjeTasarimi(**raw_proj)
    if proj.akis_diyagrami is None and proj.akis_adimlari is not None:
        comps = [c.model_dump() for c in proj.netlist.components] if proj.netlist else []
        proj.akis_diyagrami = legacy_akis_to_diyagram(proj.akis_adimlari.model_dump(), comps)

    created_label = row.created_at_label or (
        row.created_at.strftime("%d.%m.%Y %H:%M") if row.created_at else time.strftime("%d.%m.%Y %H:%M")
    )
    return SavedProjectEntry(
        id=row.id,
        created_at=created_label,
        prompt=row.prompt or proj.proje_adi,
        is_preset=False,
        badge=row.badge or "AI Tasarımım ✨",
        difficulty=row.difficulty or "Özel Kurgu",
        status=row.status or "draft",
        owner_student_id=row.owner_student_id,
        owner_student_name=owner_name,
        institution_id=row.institution_id,
        class_id=row.class_id,
        teacher_note=row.teacher_note,
        parent_note=row.parent_note,
        project=proj,
    )


def _is_individual_actor(actor: User) -> bool:
    return actor.account_type == "individual" and actor.institution_id is None


def get_saved_projects_for_user(db: Session, actor: User) -> List[SavedProjectEntry]:
    """
    Merkezi kurum, bireysel hesap ve rol izolasyonlu proje listeleme:
    - kurumsal student: yalnız kendi projeleri (institution_id + owner_student_id)
    - bireysel student: yalnız kendi kurumsuz projeleri (institution_id IS NULL + owner_student_id)
    - teacher: yalnız atandığı sınıflardaki öğrencilerin projeleri (institution_id + class_teachers/class_students)
    - school_admin / school_staff: kendi kurumundaki tüm projeler (institution_id)
    - kurumsal parent: yalnız eşleştiği kurumsal çocukların paylaşılan/onaylı projeleri
    - bireysel parent: yalnız eşleştiği bireysel çocukların paylaşılan/onaylı projeleri
    - super_admin: proje içeriklerine erişemez (boş / endpoint'te 403)
    """
    if actor.role == "super_admin":
        return []

    if _is_individual_actor(actor):
        stmt = (
            select(Project, User.display_name)
            .join(User, User.id == Project.owner_student_id)
            .where(Project.institution_id.is_(None))
            .order_by(desc(Project.updated_at))
        )
        if actor.role == "student":
            stmt = stmt.where(Project.owner_student_id == actor.id)
        elif actor.role == "parent":
            child_ids = select(ParentStudent.student_id).where(
                ParentStudent.institution_id.is_(None),
                ParentStudent.parent_id == actor.id,
            )
            stmt = stmt.where(
                Project.owner_student_id.in_(child_ids),
                Project.status.in_(("submitted", "approved")),
            )
        else:
            return []

        rows = db.execute(stmt).all()
        entries: List[SavedProjectEntry] = []
        for proj_row, owner_name in rows:
            try:
                entries.append(project_row_to_entry(proj_row, owner_name=owner_name))
            except Exception:
                continue
        return entries

    if not actor.institution_id:
        return []

    stmt = (
        select(Project, User.display_name)
        .join(User, User.id == Project.owner_student_id)
        .where(Project.institution_id == actor.institution_id)
        .order_by(desc(Project.updated_at))
    )

    if actor.role == "student":
        stmt = stmt.where(Project.owner_student_id == actor.id)
    elif actor.role == "teacher":
        assigned_class_ids = select(ClassTeacher.class_id).where(
            ClassTeacher.institution_id == actor.institution_id,
            ClassTeacher.teacher_id == actor.id,
        )
        allowed_student_ids = select(ClassStudent.student_id).where(
            ClassStudent.institution_id == actor.institution_id,
            ClassStudent.class_id.in_(assigned_class_ids),
        )
        stmt = stmt.where(Project.owner_student_id.in_(allowed_student_ids))
    elif actor.role == "parent":
        child_ids = select(ParentStudent.student_id).where(
            ParentStudent.institution_id == actor.institution_id,
            ParentStudent.parent_id == actor.id,
        )
        stmt = stmt.where(
            Project.owner_student_id.in_(child_ids),
            Project.status.in_(("submitted", "approved")),
        )
    elif actor.role in ("school_admin", "school_staff"):
        pass
    else:
        return []

    rows = db.execute(stmt).all()
    entries: List[SavedProjectEntry] = []
    for proj_row, owner_name in rows:
        try:
            entries.append(project_row_to_entry(proj_row, owner_name=owner_name))
        except Exception:
            continue
    return entries


def get_scoped_project_or_none(db: Session, actor: User, project_id: str) -> Optional[Project]:
    """
    Tekil proje erişim kontrolü. Başka kurumun, bireysel/kurumsal sınır ötesinin veya yetkisiz
    sınıf/öğrencinin projesine erişilmek istendiğinde None döner (endpoint 404 döndürerek varlık sızdırmaz).
    """
    if actor.role == "super_admin":
        return None

    if _is_individual_actor(actor):
        proj = db.execute(
            select(Project).where(
                Project.id == project_id,
                Project.institution_id.is_(None),
            )
        ).scalar_one_or_none()
        if not proj:
            return None
        if actor.role == "student":
            return proj if proj.owner_student_id == actor.id else None
        if actor.role == "parent":
            linked = db.execute(
                select(ParentStudent.id).where(
                    ParentStudent.institution_id.is_(None),
                    ParentStudent.parent_id == actor.id,
                    ParentStudent.student_id == proj.owner_student_id,
                )
            ).first()
            if not linked or proj.status not in ("submitted", "approved"):
                return None
            return proj
        return None

    if not actor.institution_id:
        return None

    proj = db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.institution_id == actor.institution_id,
        )
    ).scalar_one_or_none()
    if not proj:
        return None

    if actor.role in ("school_admin", "school_staff"):
        return proj

    if actor.role == "student":
        return proj if proj.owner_student_id == actor.id else None

    if actor.role == "teacher":
        assigned_class_ids = select(ClassTeacher.class_id).where(
            ClassTeacher.institution_id == actor.institution_id,
            ClassTeacher.teacher_id == actor.id,
        )
        in_class = db.execute(
            select(ClassStudent.id).where(
                ClassStudent.institution_id == actor.institution_id,
                ClassStudent.student_id == proj.owner_student_id,
                ClassStudent.class_id.in_(assigned_class_ids),
            )
        ).first()
        return proj if in_class else None

    if actor.role == "parent":
        linked = db.execute(
            select(ParentStudent.id).where(
                ParentStudent.institution_id == actor.institution_id,
                ParentStudent.parent_id == actor.id,
                ParentStudent.student_id == proj.owner_student_id,
            )
        ).first()
        if not linked or proj.status not in ("submitted", "approved"):
            return None
        return proj

    return None


def save_student_project(
    db: Session,
    student: User,
    project: ProjeTasarimi,
    prompt: str = "",
    project_id: Optional[str] = None,
    badge: str = "AI Tasarımım ✨",
    status: Optional[str] = None,
) -> Optional[SavedProjectEntry]:
    """
    Öğrencinin kendi projesini oluşturur veya günceller (kurumsal ve bireysel).
    Başka bir öğrencinin veya sınır dışı project_id verilirse None döner (404).
    """
    is_ind = _is_individual_actor(student)
    if not is_ind and not student.institution_id:
        return None

    class_id: Optional[str] = None
    if not is_ind and student.institution_id:
        enrollment = db.execute(
            select(ClassStudent.class_id).where(
                ClassStudent.institution_id == student.institution_id,
                ClassStudent.student_id == student.id,
            )
        ).first()
        class_id = enrollment[0] if enrollment else None

    serialized = json.dumps(project.model_dump(by_alias=True), ensure_ascii=False)

    if project_id:
        existing = db.get(Project, project_id)
        if existing:
            if existing.institution_id != student.institution_id or existing.owner_student_id != student.id:
                return None
            existing.title = project.proje_adi or "Arduino Projem"
            existing.prompt = prompt or existing.prompt or project.proje_adi
            existing.badge = badge or existing.badge
            existing.project_json = serialized
            if status in ("draft", "submitted"):
                existing.status = status
            db.flush()
            return project_row_to_entry(existing, owner_name=student.display_name)

    pid = project_id or f"proj_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}"
    eff_status = status if status in ("draft", "submitted") else "draft"
    row = Project(
        id=pid,
        institution_id=None if is_ind else student.institution_id,
        owner_student_id=student.id,
        class_id=class_id,
        title=project.proje_adi or "Arduino Projem",
        prompt=prompt or project.proje_adi,
        badge=badge or "AI Tasarımım ✨",
        difficulty="Özel Kurgu",
        status=eff_status,
        project_json=serialized,
        created_at_label=time.strftime("%d.%m.%Y %H:%M"),
    )
    db.add(row)
    db.flush()
    return project_row_to_entry(row, owner_name=student.display_name)


def delete_student_project(db: Session, actor: User, project_id: str) -> bool:
    """Yalnızca proje sahibi öğrenci (veya kurumsal ise kurum müdürü) silebilir; aksi halde False (404)."""
    if _is_individual_actor(actor):
        if actor.role != "student":
            return False
        proj = db.execute(
            select(Project).where(
                Project.id == project_id,
                Project.institution_id.is_(None),
                Project.owner_student_id == actor.id,
            )
        ).scalar_one_or_none()
        if not proj:
            return False
        db.delete(proj)
        db.flush()
        return True

    if not actor.institution_id:
        return False
    proj = db.execute(
        select(Project).where(
            Project.id == project_id,
            Project.institution_id == actor.institution_id,
        )
    ).scalar_one_or_none()
    if not proj:
        return False

    if actor.role == "student" and proj.owner_student_id != actor.id:
        return False
    if actor.role not in ("student", "school_admin", "school_staff"):
        return False

    db.delete(proj)
    db.flush()
    return True


# Legacy yardımcıları (migrasyon / geriye dönük iç çağrılar için Demo Kurum üzerinde çalışır)
def get_saved_projects() -> List[SavedProjectEntry]:
    init_db()
    from scripts.migrate_json_to_sqlite import ensure_demo_entities
    session_factory = get_session_local()
    with session_factory() as db:
        _, _, demo_student = ensure_demo_entities(db)
        db.commit()
        return get_saved_projects_for_user(db, demo_student)


def save_project_entry(
    project: ProjeTasarimi,
    prompt: str = "",
    project_id: Optional[str] = None,
    badge: str = "AI Tasarımım ✨",
) -> SavedProjectEntry:
    init_db()
    from scripts.migrate_json_to_sqlite import ensure_demo_entities
    session_factory = get_session_local()
    with session_factory() as db:
        _, _, demo_student = ensure_demo_entities(db)
        saved = save_student_project(
            db=db,
            student=demo_student,
            project=project,
            prompt=prompt,
            project_id=project_id,
            badge=badge,
        )
        db.commit()
        assert saved is not None
        return saved


def delete_saved_project(project_id: str) -> bool:
    init_db()
    from scripts.migrate_json_to_sqlite import ensure_demo_entities
    session_factory = get_session_local()
    with session_factory() as db:
        _, _, demo_student = ensure_demo_entities(db)
        deleted = delete_student_project(db, demo_student, project_id)
        db.commit()
        return deleted
