"""
Super Admin endpoints: institution lifecycle (create/suspend/activate),
institution-level quotas, system AI parameters, and aggregate non-PII usage stats.
"""

import re
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.deps import require_role
from app.auth.security import hash_secret
from app.db.models import Classroom, Institution, Project, UsageCounter, User
from app.db.session import get_db
from app.services.audit_service import record_audit_event
from app.services.auth_service import revoke_all_user_sessions

router = APIRouter(prefix="/api/super-admin", tags=["super_admin"])


class CreateInstitutionRequest(BaseModel):
    name: str
    slug: Optional[str] = None
    daily_message_limit: int = Field(default=500, ge=1)
    daily_project_limit: int = Field(default=200, ge=1)
    student_daily_message_limit: Optional[int] = Field(default=None, ge=1)
    student_daily_project_limit: Optional[int] = Field(default=None, ge=1)
    initial_admin_username: Optional[str] = None
    initial_admin_password: Optional[str] = None
    initial_admin_display_name: Optional[str] = "Okul Müdürü"


class UpdateInstitutionRequest(BaseModel):
    name: Optional[str] = None
    status: Optional[str] = Field(default=None, description="active | suspended")
    daily_message_limit: Optional[int] = Field(default=None, ge=1)
    daily_project_limit: Optional[int] = Field(default=None, ge=1)
    student_daily_message_limit: Optional[int] = Field(default=None, ge=1)
    student_daily_project_limit: Optional[int] = Field(default=None, ge=1)


class UpdateSystemSettingsRequest(BaseModel):
    default_model: Optional[str] = None
    allowed_models: Optional[List[str]] = None
    quotas: Optional[dict] = None
    provider_keys: Optional[dict] = None


class FetchProviderModelsRequest(BaseModel):
    provider_keys: Optional[dict] = None


def _slugify(text: str) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    cleaned = text.translate(tr_map).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "-", cleaned).strip("-")
    return cleaned or "kurum"


def _client_ip(request: Request) -> Optional[str]:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


@router.get("/institutions")
def list_institutions_endpoint(
    _actor: User = Depends(require_role("super_admin")),
    db: Session = Depends(get_db),
):
    insts = db.execute(select(Institution).order_by(Institution.created_at.desc())).scalars().all()
    results: List[dict] = []
    for inst in insts:
        user_count = db.execute(
            select(func.count(User.id)).where(User.institution_id == inst.id)
        ).scalar() or 0
        class_count = db.execute(
            select(func.count(Classroom.id)).where(Classroom.institution_id == inst.id)
        ).scalar() or 0
        project_count = db.execute(
            select(func.count(Project.id)).where(Project.institution_id == inst.id)
        ).scalar() or 0
        results.append(
            {
                "id": inst.id,
                "name": inst.name,
                "slug": inst.slug,
                "status": inst.status,
                "daily_message_limit": inst.daily_message_limit,
                "daily_project_limit": inst.daily_project_limit,
                "student_daily_message_limit": inst.student_daily_message_limit,
                "student_daily_project_limit": inst.student_daily_project_limit,
                "user_count": user_count,
                "class_count": class_count,
                "project_count": project_count,
                "created_at": inst.created_at.isoformat() if inst.created_at else "",
            }
        )
    return results


@router.post("/institutions")
def create_institution_endpoint(
    req: CreateInstitutionRequest,
    request: Request,
    actor: User = Depends(require_role("super_admin")),
    db: Session = Depends(get_db),
):
    clean_name = req.name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Kurum adı boş olamaz.")
    slug = (req.slug or _slugify(clean_name)).strip().lower()
    if db.execute(select(Institution.id).where(Institution.slug == slug)).first():
        raise HTTPException(status_code=409, detail="Bu kurum kısa kodu (slug) zaten kullanımda.")

    inst = Institution(
        name=clean_name,
        slug=slug,
        status="active",
        daily_message_limit=req.daily_message_limit,
        daily_project_limit=req.daily_project_limit,
        student_daily_message_limit=req.student_daily_message_limit,
        student_daily_project_limit=req.student_daily_project_limit,
    )
    db.add(inst)
    db.flush()

    created_admin_username = None
    if req.initial_admin_username and req.initial_admin_password:
        if len(req.initial_admin_password) < 8:
            raise HTTPException(status_code=400, detail="İlk müdür parolası en az 8 karakter olmalıdır.")
        uname = req.initial_admin_username.strip()
        if db.execute(select(User.id).where(User.username == uname)).first():
            raise HTTPException(status_code=409, detail="Müdür kullanıcı adı zaten kullanımda.")
        admin_user = User(
            institution_id=inst.id,
            role="school_admin",
            username=uname,
            display_name=(req.initial_admin_display_name or "Okul Müdürü").strip(),
            avatar="🏫",
            password_hash=hash_secret(req.initial_admin_password),
            is_active=True,
        )
        db.add(admin_user)
        created_admin_username = uname

    record_audit_event(
        db=db,
        action="institution.create",
        actor=actor,
        target_type="institution",
        target_id=inst.id,
        metadata={"status": "active"},
        ip_address=_client_ip(request),
        institution_id=inst.id,
    )
    db.commit()
    return {
        "id": inst.id,
        "name": inst.name,
        "slug": inst.slug,
        "status": inst.status,
        "daily_message_limit": inst.daily_message_limit,
        "daily_project_limit": inst.daily_project_limit,
        "initial_admin_username": created_admin_username,
    }


@router.patch("/institutions/{inst_id}")
def update_institution_endpoint(
    inst_id: str,
    req: UpdateInstitutionRequest,
    request: Request,
    actor: User = Depends(require_role("super_admin")),
    db: Session = Depends(get_db),
):
    inst = db.get(Institution, inst_id)
    if not inst:
        raise HTTPException(status_code=404, detail="Kurum bulunamadı.")

    if req.name is not None and req.name.strip():
        inst.name = req.name.strip()
    if req.status is not None:
        if req.status not in ("active", "suspended"):
            raise HTTPException(status_code=400, detail="Geçersiz kurum durumu.")
        inst.status = req.status
        if req.status == "suspended":
            # Kurum askıya alındığında kurumdaki tüm aktif oturumları düşür
            uid_rows = db.execute(select(User.id).where(User.institution_id == inst.id)).scalars().all()
            for uid in uid_rows:
                revoke_all_user_sessions(db, uid)
    if req.daily_message_limit is not None:
        inst.daily_message_limit = req.daily_message_limit
    if req.daily_project_limit is not None:
        inst.daily_project_limit = req.daily_project_limit
    if req.student_daily_message_limit is not None:
        inst.student_daily_message_limit = req.student_daily_message_limit
    if req.student_daily_project_limit is not None:
        inst.student_daily_project_limit = req.student_daily_project_limit

    record_audit_event(
        db=db,
        action="institution.update",
        actor=actor,
        target_type="institution",
        target_id=inst.id,
        metadata={"status": inst.status},
        ip_address=_client_ip(request),
        institution_id=inst.id,
    )
    db.commit()
    return {
        "id": inst.id,
        "name": inst.name,
        "slug": inst.slug,
        "status": inst.status,
        "daily_message_limit": inst.daily_message_limit,
        "daily_project_limit": inst.daily_project_limit,
        "student_daily_message_limit": inst.student_daily_message_limit,
        "student_daily_project_limit": inst.student_daily_project_limit,
    }


@router.get("/stats")
def aggregate_usage_stats_endpoint(
    _actor: User = Depends(require_role("super_admin")),
    db: Session = Depends(get_db),
):
    """
    super_admin için kişisel veri ve proje içeriği İÇERMEYEN agregre kullanım istatistikleri.
    """
    total_insts = db.execute(select(func.count(Institution.id))).scalar() or 0
    active_insts = db.execute(
        select(func.count(Institution.id)).where(Institution.status == "active")
    ).scalar() or 0
    total_projects = db.execute(select(func.count(Project.id))).scalar() or 0

    role_counts_rows = db.execute(
        select(User.role, func.count(User.id)).group_by(User.role)
    ).all()
    role_counts = {role: cnt for role, cnt in role_counts_rows}

    usage_rows = db.execute(
        select(
            UsageCounter.institution_id,
            func.sum(UsageCounter.messages_count),
            func.sum(UsageCounter.projects_count),
            func.sum(UsageCounter.tokens_used),
        )
        .where(UsageCounter.scope_key == "institution")
        .group_by(UsageCounter.institution_id)
    ).all()

    inst_usage = [
        {
            "institution_id": iid,
            "total_messages": int(msgs or 0),
            "total_projects_generated": int(projs or 0),
            "total_tokens": int(toks or 0),
        }
        for iid, msgs, projs, toks in usage_rows
    ]

    # Bireysel (B2C) agregre, kişisel veri içermeyen sayaçlar
    ind_students_count = db.execute(
        select(func.count(User.id)).where(
            User.account_type == "individual",
            User.institution_id.is_(None),
            User.role == "student",
        )
    ).scalar() or 0
    ind_parents_count = db.execute(
        select(func.count(User.id)).where(
            User.account_type == "individual",
            User.institution_id.is_(None),
            User.role == "parent",
        )
    ).scalar() or 0
    ind_projects_count = db.execute(
        select(func.count(Project.id)).where(Project.institution_id.is_(None))
    ).scalar() or 0
    ind_usage_row = db.execute(
        select(
            func.sum(UsageCounter.messages_count),
            func.sum(UsageCounter.projects_count),
            func.sum(UsageCounter.tokens_used),
        ).where(UsageCounter.tenant_key == "individual")
    ).first()
    ind_usage = {
        "total_messages": int((ind_usage_row[0] if ind_usage_row else 0) or 0),
        "total_projects_generated": int((ind_usage_row[1] if ind_usage_row else 0) or 0),
        "total_tokens": int((ind_usage_row[2] if ind_usage_row else 0) or 0),
    }

    return {
        "institutions_total": total_insts,
        "institutions_active": active_insts,
        "projects_total_count": total_projects,
        "users_by_role": role_counts,
        "institution_usage": inst_usage,
        "individual_students_count": int(ind_students_count),
        "individual_parents_count": int(ind_parents_count),
        "individual_projects_count": int(ind_projects_count),
        "individual_usage": ind_usage,
    }


@router.get("/settings")
def get_system_settings_endpoint(
    refresh: bool = False,
    _actor: User = Depends(require_role("super_admin")),
    db: Session = Depends(get_db),
):
    from app.services.settings_service import get_super_admin_settings_view
    return get_super_admin_settings_view(db, force_refresh_models=refresh)


@router.post("/fetch-models")
def fetch_provider_models_endpoint(
    req: FetchProviderModelsRequest,
    _actor: User = Depends(require_role("super_admin")),
    db: Session = Depends(get_db),
):
    from app.services.settings_service import fetch_models_for_keys
    return fetch_models_for_keys(db=db, override_keys=req.provider_keys, force_refresh=True)


@router.put("/settings")
def put_system_settings_endpoint(
    req: UpdateSystemSettingsRequest,
    request: Request,
    actor: User = Depends(require_role("super_admin")),
    db: Session = Depends(get_db),
):
    from app.services.settings_service import update_super_admin_settings
    return update_super_admin_settings(
        db=db,
        actor=actor,
        default_model=req.default_model,
        quotas=req.quotas,
        provider_keys=req.provider_keys,
        ip_address=_client_ip(request),
    )

