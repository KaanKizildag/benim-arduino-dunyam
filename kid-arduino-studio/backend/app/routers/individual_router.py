"""
Individual (B2C) student & parent family-management endpoints:
- Student: pairing code generation, linked parents list, personal inventory persistence.
- Parent: create individual child profile, link existing student via pairing code,
  unlink child, reset child PIN, send project feedback/congratulation note, manage child inventory.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, desc, func, select
from sqlalchemy.orm import Session

from app.auth.deps import require_role
from app.auth.security import generate_join_code, hash_secret, validate_pin_format
from app.db.models import (
    Consent,
    Notification,
    ParentPairingCode,
    ParentStudent,
    Project,
    User,
    UserInventory,
    utcnow,
)
from app.db.session import get_db
from app.repositories.projects_repo import get_scoped_project_or_none, project_row_to_entry
from app.repositories.scoped_repo import ScopedRepository, get_scoped_repo
from app.services.audit_service import record_audit_event
from app.services.auth_service import (
    check_ip_rate_limit,
    reset_student_pin_for_actor,
    validate_individual_username,
)

router = APIRouter(tags=["individual"])

PAIRING_CODE_TTL_HOURS = 24
DEFAULT_INDIVIDUAL_STARTER_KIT = [
    "ARDUINO_UNO",
    "BREADBOARD",
    "LED_RED",
    "RESISTOR_220",
    "LDR_SENSOR",
    "BUZZER",
]


class SavePersonalInventoryRequest(BaseModel):
    inventory: List[str] = Field(default_factory=list)


class CreateIndividualChildRequest(BaseModel):
    display_name: str
    username: str
    pin: str
    avatar: str = "🧑‍🚀"
    relation_label: str = "Veli"


class LinkStudentByCodeRequest(BaseModel):
    pairing_code: str = Field(..., description="Öğrencinin ürettiği 8 haneli eşleştirme kodu")
    relation_label: str = Field(default="Veli", description="Anne / Baba / Veli")


class ResetChildPinRequest(BaseModel):
    new_pin: Optional[str] = Field(default=None, description="Opsiyonel 4-6 haneli yeni PIN")


class ParentProjectFeedbackRequest(BaseModel):
    parent_note: str = Field(..., description="Velinin tebrik veya geri bildirim notu")


def _client_ip(request: Request) -> Optional[str]:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_pairing_code(raw: str) -> str:
    clean = raw.strip().upper()
    if len(clean) == 8:
        return f"{clean[:4]}-{clean[4:]}"
    return clean


def _ensure_individual_student(actor: User) -> None:
    if actor.role != "student" or actor.account_type != "individual" or actor.institution_id is not None:
        raise HTTPException(
            status_code=403,
            detail="Bu işlem yalnızca bireysel (kurumdan bağımsız) öğrenci hesapları içindir.",
        )


def _ensure_individual_parent(actor: User) -> None:
    if actor.role != "parent" or actor.account_type != "individual" or actor.institution_id is not None:
        raise HTTPException(
            status_code=403,
            detail="Bu işlem yalnızca bireysel veli hesapları içindir.",
        )


def _normalize_inventory_keys(keys: List[str]) -> List[str]:
    cleaned: List[str] = []
    seen = set()
    for raw in keys:
        k = str(raw or "").strip().upper()
        if not k or k in seen:
            continue
        seen.add(k)
        cleaned.append(k)
    for base_part in ("ARDUINO_UNO", "BREADBOARD"):
        if base_part not in cleaned:
            cleaned.insert(0, base_part)
    return cleaned


def _replace_user_inventory(db: Session, student_id: str, keys: List[str], updated_by_id: str) -> List[str]:
    normalized = _normalize_inventory_keys(keys)
    db.execute(delete(UserInventory).where(UserInventory.user_id == student_id))
    for k in normalized:
        db.add(
            UserInventory(
                user_id=student_id,
                component_key=k,
                quantity=1,
                updated_by=updated_by_id,
            )
        )
    db.flush()
    return normalized


def _get_user_inventory_keys(db: Session, student_id: str) -> List[str]:
    rows = db.execute(
        select(UserInventory.component_key)
        .where(UserInventory.user_id == student_id, UserInventory.quantity > 0)
        .order_by(UserInventory.component_key.asc())
    ).scalars().all()
    if not rows:
        return list(DEFAULT_INDIVIDUAL_STARTER_KIT)
    return _normalize_inventory_keys(list(rows))


# ------------------------------------------------------------------
# Bağımsız Öğrenci Uçları
# ------------------------------------------------------------------

@router.post("/api/student/pairing-code")
def generate_student_pairing_code_endpoint(
    request: Request,
    actor: User = Depends(require_role("student")),
    db: Session = Depends(get_db),
):
    _ensure_individual_student(actor)
    now = utcnow()

    # Önceki kullanılmamış kodları iptal et (her öğrencinin en fazla 1 aktif kodu olur)
    old_codes = db.execute(
        select(ParentPairingCode).where(
            ParentPairingCode.student_id == actor.id,
            ParentPairingCode.used_at.is_(None),
        )
    ).scalars().all()
    for old in old_codes:
        old.expires_at = now - timedelta(seconds=1)

    code = generate_join_code(8)
    while db.execute(select(ParentPairingCode.id).where(ParentPairingCode.code == code)).first():
        code = generate_join_code(8)

    expires_at = now + timedelta(hours=PAIRING_CODE_TTL_HOURS)
    row = ParentPairingCode(
        student_id=actor.id,
        code=code,
        expires_at=expires_at,
    )
    db.add(row)
    db.flush()

    record_audit_event(
        db=db,
        action="individual.pairing_code_generated",
        actor=actor,
        target_type="parent_pairing_code",
        target_id=row.id,
        metadata={"status": "generated"},
        ip_address=_client_ip(request),
    )
    db.commit()
    return {
        "code": row.code,
        "formatted_code": _format_pairing_code(row.code),
        "expires_at": row.expires_at.isoformat(),
    }


@router.get("/api/student/parents")
def list_student_parents_endpoint(
    actor: User = Depends(require_role("student")),
    db: Session = Depends(get_db),
):
    _ensure_individual_student(actor)
    now = utcnow()

    links = db.execute(
        select(ParentStudent).where(
            ParentStudent.institution_id.is_(None),
            ParentStudent.student_id == actor.id,
        )
    ).scalars().all()

    parents_list: List[Dict[str, Any]] = []
    for lnk in links:
        par = db.get(User, lnk.parent_id)
        if not par or par.institution_id is not None or par.account_type != "individual":
            continue
        consent = db.execute(
            select(Consent).where(
                Consent.institution_id.is_(None),
                Consent.parent_id == par.id,
                Consent.student_id == actor.id,
            )
        ).scalar_one_or_none()
        parents_list.append(
            {
                "parent_id": par.id,
                "display_name": par.display_name,
                "avatar": par.avatar,
                "relation_label": lnk.relation_label,
                "consent_active": bool(consent and consent.is_active),
                "linked_at": lnk.created_at.isoformat() if lnk.created_at else "",
            }
        )

    active_code_row = db.execute(
        select(ParentPairingCode)
        .where(
            ParentPairingCode.student_id == actor.id,
            ParentPairingCode.used_at.is_(None),
        )
        .order_by(desc(ParentPairingCode.created_at))
    ).scalars().first()

    active_code: Optional[Dict[str, Any]] = None
    if active_code_row:
        exp_utc = _as_utc(active_code_row.expires_at)
        if exp_utc and exp_utc > now:
            active_code = {
                "code": active_code_row.code,
                "formatted_code": _format_pairing_code(active_code_row.code),
                "expires_at": exp_utc.isoformat(),
            }

    return {
        "parents": parents_list,
        "has_active_consent": any(p["consent_active"] for p in parents_list),
        "active_pairing_code": active_code,
    }


@router.put("/api/student/my-inventory")
def save_student_personal_inventory_endpoint(
    req: SavePersonalInventoryRequest,
    request: Request,
    actor: User = Depends(require_role("student")),
    db: Session = Depends(get_db),
):
    _ensure_individual_student(actor)
    updated = _replace_user_inventory(db, actor.id, req.inventory, updated_by_id=actor.id)
    record_audit_event(
        db=db,
        action="individual.inventory_update",
        actor=actor,
        target_type="user",
        target_id=actor.id,
        metadata={"component_count": len(updated)},
        ip_address=_client_ip(request),
    )
    db.commit()
    return {"inventory": updated}


# ------------------------------------------------------------------
# Bireysel Veli Uçları
# ------------------------------------------------------------------

@router.post("/api/parent/children")
def create_individual_child_endpoint(
    req: CreateIndividualChildRequest,
    request: Request,
    actor: User = Depends(require_role("parent")),
    db: Session = Depends(get_db),
):
    _ensure_individual_parent(actor)
    clean_name = (req.display_name or "").strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Çocuğun görünen adı boş olamaz.")

    clean_uname = validate_individual_username(req.username)
    clean_pin = (req.pin or "").strip()
    if not validate_pin_format(clean_pin):
        raise HTTPException(status_code=400, detail="Çocuk PIN kodu 4 ile 6 haneli rakamlardan oluşmalıdır.")

    if db.execute(select(User.id).where(func.lower(User.username) == clean_uname)).first():
        raise HTTPException(status_code=409, detail="Bu kullanıcı adı zaten kullanımda. Farklı bir kullanıcı adı seçin.")

    child = User(
        institution_id=None,
        account_type="individual",
        role="student",
        username=clean_uname,
        email=None,  # KVKK: öğrenciler için e-posta toplanmaz
        display_name=clean_name,
        avatar=(req.avatar or "🧑‍🚀").strip()[:16] or "🧑‍🚀",
        pin_hash=hash_secret(clean_pin),
        is_active=True,
    )
    db.add(child)
    db.flush()

    rel_label = (req.relation_label or "Veli").strip()[:48] or "Veli"
    link = ParentStudent(
        institution_id=None,
        parent_id=actor.id,
        student_id=child.id,
        relation_label=rel_label,
    )
    db.add(link)
    db.flush()

    record_audit_event(
        db=db,
        action="individual.child_create",
        actor=actor,
        target_type="user",
        target_id=child.id,
        metadata={"role": "student", "status": "created"},
        ip_address=_client_ip(request),
    )
    db.commit()

    return {
        "student_id": child.id,
        "display_name": child.display_name,
        "username": child.username,
        "avatar": child.avatar,
        "relation_label": rel_label,
        "consent_active": False,
    }


@router.post("/api/parent/link-student")
def link_individual_student_by_code_endpoint(
    req: LinkStudentByCodeRequest,
    request: Request,
    actor: User = Depends(require_role("parent")),
    db: Session = Depends(get_db),
):
    _ensure_individual_parent(actor)
    ip = _client_ip(request)
    check_ip_rate_limit(ip, "parent_link_student")

    normalized_code = "".join(ch for ch in (req.pairing_code or "").upper() if ch.isalnum())
    if len(normalized_code) < 6:
        raise HTTPException(status_code=400, detail="Lütfen öğrencinin paylaştığı 8 haneli eşleştirme kodunu girin.")

    code_row = db.execute(
        select(ParentPairingCode).where(ParentPairingCode.code == normalized_code)
    ).scalar_one_or_none()
    if not code_row:
        raise HTTPException(status_code=404, detail="Geçersiz veya bulunamayan eşleştirme kodu.")

    now = utcnow()
    if code_row.used_at is not None:
        raise HTTPException(status_code=400, detail="Bu eşleştirme kodu daha önce kullanılmış. Öğrenciden yeni kod üretebilirsiniz.")

    exp_utc = _as_utc(code_row.expires_at)
    if not exp_utc or exp_utc <= now:
        raise HTTPException(status_code=400, detail="Bu eşleştirme kodunun süresi dolmuş. Öğrenciden yeni kod üretebilirsiniz.")

    student = db.get(User, code_row.student_id)
    if (
        not student
        or not student.is_active
        or student.role != "student"
        or student.account_type != "individual"
        or student.institution_id is not None
    ):
        raise HTTPException(status_code=404, detail="Eşleştirilecek bireysel öğrenci hesabı bulunamadı.")

    existing = db.execute(
        select(ParentStudent).where(
            ParentStudent.parent_id == actor.id,
            ParentStudent.student_id == student.id,
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="Bu öğrenci zaten hesabınıza bağlı.")

    rel_label = (req.relation_label or "Veli").strip()[:48] or "Veli"
    db.add(
        ParentStudent(
            institution_id=None,
            parent_id=actor.id,
            student_id=student.id,
            relation_label=rel_label,
        )
    )
    code_row.used_at = now
    code_row.used_by_parent_id = actor.id

    db.add(
        Notification(
            institution_id=None,
            recipient_user_id=student.id,
            title="👪 Velin Hesabına Bağlandı!",
            message=f"{actor.display_name} ({rel_label}) artık projelerini görebilir ve sana tebrik notu bırakabilir 🎉",
            notification_type="parent_linked",
        )
    )

    record_audit_event(
        db=db,
        action="individual.parent_link",
        actor=actor,
        target_type="user",
        target_id=student.id,
        metadata={"status": "linked"},
        ip_address=ip,
    )
    db.commit()

    return {
        "linked": True,
        "student_id": student.id,
        "display_name": student.display_name,
        "username": student.username,
        "avatar": student.avatar,
        "relation_label": rel_label,
    }


@router.delete("/api/parent/children/{student_id}/unlink")
def unlink_individual_child_endpoint(
    student_id: str,
    request: Request,
    repo: ScopedRepository = Depends(get_scoped_repo),
    actor: User = Depends(require_role("parent")),
):
    _ensure_individual_parent(actor)
    student = repo.get_accessible_student_or_404(student_id)

    repo.db.execute(
        delete(ParentStudent).where(
            ParentStudent.institution_id.is_(None),
            ParentStudent.parent_id == actor.id,
            ParentStudent.student_id == student.id,
        )
    )
    # Bu velinin ilgili öğrenciye verdiği rızayı da pasife çek
    consent = repo.db.execute(
        select(Consent).where(
            Consent.institution_id.is_(None),
            Consent.parent_id == actor.id,
            Consent.student_id == student.id,
        )
    ).scalar_one_or_none()
    if consent and consent.is_active:
        consent.is_active = False
        consent.revoked_at = utcnow()

    record_audit_event(
        db=repo.db,
        action="individual.parent_unlink",
        actor=actor,
        target_type="user",
        target_id=student.id,
        metadata={"status": "unlinked"},
        ip_address=_client_ip(request),
    )
    repo.db.commit()
    return {"unlinked": True, "student_id": student.id}


@router.post("/api/parent/children/{student_id}/reset-pin")
def reset_individual_child_pin_endpoint(
    student_id: str,
    request: Request,
    req: Optional[ResetChildPinRequest] = None,
    repo: ScopedRepository = Depends(get_scoped_repo),
    actor: User = Depends(require_role("parent")),
):
    _ensure_individual_parent(actor)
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
        "username": student.username,
        "new_pin": new_pin,
    }


@router.post("/api/parent/projects/{project_id}/feedback")
def parent_project_feedback_endpoint(
    project_id: str,
    req: ParentProjectFeedbackRequest,
    request: Request,
    actor: User = Depends(require_role("parent")),
    db: Session = Depends(get_db),
):
    _ensure_individual_parent(actor)
    note = (req.parent_note or "").strip()
    if not note:
        raise HTTPException(status_code=400, detail="Lütfen çocuğunuz için kısa bir tebrik veya geri bildirim notu yazın.")

    proj: Optional[Project] = get_scoped_project_or_none(db, actor, project_id)
    if not proj or proj.institution_id is not None:
        raise HTTPException(status_code=404, detail="Proje bulunamadı.")

    proj.parent_note = note[:600]
    db.add(
        Notification(
            institution_id=None,
            recipient_user_id=proj.owner_student_id,
            title="💌 Velinden Tebrik Notu Var!",
            message=f"{actor.display_name}, '{proj.title}' projene not bıraktı: \"{proj.parent_note[:140]}\"",
            notification_type="parent_feedback",
            related_project_id=proj.id,
        )
    )
    record_audit_event(
        db=db,
        action="individual.parent_feedback",
        actor=actor,
        target_type="project",
        target_id=proj.id,
        metadata={"status": "updated"},
        ip_address=_client_ip(request),
    )
    db.commit()

    owner = db.get(User, proj.owner_student_id)
    return project_row_to_entry(proj, owner_name=owner.display_name if owner else None)


@router.get("/api/parent/children/{student_id}/inventory")
def get_individual_child_inventory_endpoint(
    student_id: str,
    repo: ScopedRepository = Depends(get_scoped_repo),
    actor: User = Depends(require_role("parent")),
):
    _ensure_individual_parent(actor)
    student = repo.get_accessible_student_or_404(student_id)
    return {
        "student_id": student.id,
        "inventory": _get_user_inventory_keys(repo.db, student.id),
    }


@router.put("/api/parent/children/{student_id}/inventory")
def update_individual_child_inventory_endpoint(
    student_id: str,
    req: SavePersonalInventoryRequest,
    request: Request,
    repo: ScopedRepository = Depends(get_scoped_repo),
    actor: User = Depends(require_role("parent")),
):
    _ensure_individual_parent(actor)
    student = repo.get_accessible_student_or_404(student_id)
    updated = _replace_user_inventory(repo.db, student.id, req.inventory, updated_by_id=actor.id)
    record_audit_event(
        db=repo.db,
        action="individual.child_inventory_update",
        actor=actor,
        target_type="user",
        target_id=student.id,
        metadata={"component_count": len(updated)},
        ip_address=_client_ip(request),
    )
    repo.db.commit()
    return {"student_id": student.id, "inventory": updated}
