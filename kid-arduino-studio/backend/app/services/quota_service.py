"""
Daily student and institution AI usage quota tracking & enforcement.

- Cache hits (is_cache_hit=True) do NOT consume daily message or project quotas.
- Exceeding student or institution limits raises HTTP 429 with encouraging,
  child-friendly Turkish messages.
"""

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Institution, UsageCounter, User
from app.services.settings_service import get_quota_defaults


def _today_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _get_or_create_counter(
    db: Session,
    tenant_key: str,
    scope_key: str,
    usage_date: str,
    institution_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> UsageCounter:
    row = db.execute(
        select(UsageCounter).where(
            UsageCounter.tenant_key == tenant_key,
            UsageCounter.scope_key == scope_key,
            UsageCounter.usage_date == usage_date,
        )
    ).scalar_one_or_none()
    if not row:
        row = UsageCounter(
            institution_id=institution_id,
            tenant_key=tenant_key,
            user_id=user_id,
            scope_key=scope_key,
            usage_date=usage_date,
            messages_count=0,
            projects_count=0,
            tokens_used=0,
        )
        db.add(row)
        db.flush()
    return row


def resolve_effective_limits(db: Session, inst: Institution) -> Dict[str, int]:
    defaults = get_quota_defaults(db)
    inst_msg_limit = inst.daily_message_limit or defaults["institution_daily_message_limit"]
    inst_proj_limit = inst.daily_project_limit or defaults["institution_daily_project_limit"]
    stu_msg_limit = inst.student_daily_message_limit or defaults["student_daily_message_limit"]
    stu_proj_limit = inst.student_daily_project_limit or defaults["student_daily_project_limit"]
    return {
        "institution_daily_message_limit": inst_msg_limit,
        "institution_daily_project_limit": inst_proj_limit,
        "student_daily_message_limit": stu_msg_limit,
        "student_daily_project_limit": stu_proj_limit,
    }


def resolve_effective_individual_limits(db: Session, _actor: User) -> Dict[str, int]:
    """
    Bireysel (B2C) kullanıcı günlük kota çözümleyici.
    İleride abonelik / paket tablosu eklendiğinde bu fonksiyon kullanıcının paket limitini dönecektir.
    """
    defaults = get_quota_defaults(db)
    return {
        "daily_message_limit": defaults["individual_daily_message_limit"],
        "daily_project_limit": defaults["individual_daily_project_limit"],
    }


def get_quota_status_for_user(db: Session, user: User) -> Optional[Dict[str, Any]]:
    today = _today_str()

    if user.account_type == "individual" and user.institution_id is None:
        if user.role != "student":
            return None
        limits = resolve_effective_individual_limits(db, user)
        user_counter = db.execute(
            select(UsageCounter).where(
                UsageCounter.tenant_key == "individual",
                UsageCounter.scope_key == f"user:{user.id}",
                UsageCounter.usage_date == today,
            )
        ).scalar_one_or_none()
        used_msgs = user_counter.messages_count if user_counter else 0
        used_projs = user_counter.projects_count if user_counter else 0
        return {
            "date": today,
            "used_messages": used_msgs,
            "used_projects": used_projs,
            "limit_messages": limits["daily_message_limit"],
            "limit_projects": limits["daily_project_limit"],
            "remaining_messages": max(0, limits["daily_message_limit"] - used_msgs),
            "remaining_projects": max(0, limits["daily_project_limit"] - used_projs),
        }

    if not user.institution_id:
        return None
    inst = db.get(Institution, user.institution_id)
    if not inst:
        return None

    limits = resolve_effective_limits(db, inst)
    user_counter = db.execute(
        select(UsageCounter).where(
            UsageCounter.tenant_key == inst.id,
            UsageCounter.scope_key == f"user:{user.id}",
            UsageCounter.usage_date == today,
        )
    ).scalar_one_or_none()

    used_msgs = user_counter.messages_count if user_counter else 0
    used_projs = user_counter.projects_count if user_counter else 0

    return {
        "date": today,
        "used_messages": used_msgs,
        "used_projects": used_projs,
        "limit_messages": limits["student_daily_message_limit"],
        "limit_projects": limits["student_daily_project_limit"],
        "remaining_messages": max(0, limits["student_daily_message_limit"] - used_msgs),
        "remaining_projects": max(0, limits["student_daily_project_limit"] - used_projs),
    }


def enforce_and_record_ai_quota(
    db: Session,
    actor: User,
    is_project_generation: bool = True,
    is_cache_hit: bool = False,
    tokens_used: int = 0,
) -> None:
    """
    Önbellek isabeti (is_cache_hit=True) ise kotadan DÜŞMEZ ve engellemez.
    Gerçek LLM çağrılarında kurumsal veya bireysel günlük kotaları denetler;
    uygunsa sayacı artırır, aşılmışsa 429 fırlatır.
    """
    if is_cache_hit:
        return

    today = _today_str()

    # Bireysel (B2C) kullanıcı günlük kota denetimi
    if actor.account_type == "individual" and actor.institution_id is None:
        limits = resolve_effective_individual_limits(db, actor)
        user_counter = _get_or_create_counter(
            db=db,
            tenant_key="individual",
            scope_key=f"user:{actor.id}",
            usage_date=today,
            institution_id=None,
            user_id=actor.id,
        )
        if is_project_generation and user_counter.projects_count >= limits["daily_project_limit"]:
            raise HTTPException(
                status_code=429,
                detail=(
                    "🎨 Bugün harika projeler ürettin ve günlük proje hakkını tamamladın genç mucit! "
                    "Şimdi tasarladığın devreleri kurup çalıştırabilir, yarın yepyeni projeler hayal edebilirsin 🚀"
                ),
            )
        if user_counter.messages_count >= limits["daily_message_limit"]:
            raise HTTPException(
                status_code=429,
                detail=(
                    "💬 Bugünkü yapay zeka mesaj hakkını tamamladın genç mucit! "
                    "Devreni breadboard üzerinde deneyip yarın yeni sorularla devam edebilirsin ✨"
                ),
            )
        user_counter.messages_count += 1
        if is_project_generation:
            user_counter.projects_count += 1
        if tokens_used > 0:
            user_counter.tokens_used += tokens_used
        db.commit()
        return

    if not actor.institution_id:
        return

    inst = db.get(Institution, actor.institution_id)
    if not inst:
        raise HTTPException(status_code=403, detail="Kurum kaydı bulunamadı.")

    limits = resolve_effective_limits(db, inst)

    inst_counter = _get_or_create_counter(
        db=db,
        tenant_key=inst.id,
        scope_key="institution",
        usage_date=today,
        institution_id=inst.id,
        user_id=None,
    )
    user_counter = _get_or_create_counter(
        db=db,
        tenant_key=inst.id,
        scope_key=f"user:{actor.id}",
        usage_date=today,
        institution_id=inst.id,
        user_id=actor.id,
    )

    # 1. Kurum bazlı üst limit kontrolü
    if inst_counter.messages_count >= limits["institution_daily_message_limit"]:
        raise HTTPException(
            status_code=429,
            detail=(
                "🌟 Okulumuzun bugünkü yapay zeka üretim kotası tamamlandı! "
                "Mevcut kayıtlı projelerinizi inceleyip çalıştırabilir, yarın yepyeni fikirlerle devam edebilirsiniz 🚀"
            ),
        )
    if is_project_generation and inst_counter.projects_count >= limits["institution_daily_project_limit"]:
        raise HTTPException(
            status_code=429,
            detail=(
                "🌟 Okulumuzun bugünkü yeni proje üretim kotası doldu! "
                "Kayıtlı projelerinizi kurup deneyebilir, yarın yeni projeler tasarlayabilirsiniz 🚀"
            ),
        )

    # 2. Öğrenci başına günlük kota kontrolü
    if actor.role == "student":
        if is_project_generation and user_counter.projects_count >= limits["student_daily_project_limit"]:
            raise HTTPException(
                status_code=429,
                detail=(
                    "🎨 Bugün harika projeler ürettin ve günlük proje hakkını tamamladın genç mucit! "
                    "Şimdi tasarladığın devreleri kurup çalıştırabilir, yarın yepyeni projeler hayal edebilirsin 🚀"
                ),
            )
        if user_counter.messages_count >= limits["student_daily_message_limit"]:
            raise HTTPException(
                status_code=429,
                detail=(
                    "💬 Bugünkü yapay zeka mesaj hakkını tamamladın genç mucit! "
                    "Devreni breadboard üzerinde deneyip yarın yeni sorularla devam edebilirsin ✨"
                ),
            )

    # 3. Sayaçları artır
    inst_counter.messages_count += 1
    user_counter.messages_count += 1
    if is_project_generation:
        inst_counter.projects_count += 1
        user_counter.projects_count += 1
    if tokens_used > 0:
        inst_counter.tokens_used += tokens_used
        user_counter.tokens_used += tokens_used

    db.commit()
