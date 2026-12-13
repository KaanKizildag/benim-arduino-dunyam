"""
Audit logging service for privileged and security-sensitive operations.
"""

import json
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.models import AuditLog, User


def record_audit_event(
    db: Session,
    action: str,
    actor: Optional[User] = None,
    target_type: str = "",
    target_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
    institution_id: Optional[str] = None,
) -> AuditLog:
    eff_inst = institution_id if institution_id is not None else (actor.institution_id if actor else None)
    safe_meta = metadata or {}
    row = AuditLog(
        institution_id=eff_inst,
        actor_user_id=actor.id if actor else None,
        actor_role=actor.role if actor else "anonymous",
        action=action,
        target_type=target_type,
        target_id=target_id,
        metadata_json=json.dumps(safe_meta, ensure_ascii=False),
        ip_address=ip_address,
    )
    db.add(row)
    db.flush()
    return row


def list_audit_logs_for_actor(db: Session, actor: User, limit: int = 100) -> List[Dict[str, Any]]:
    """
    - school_admin / school_staff: yalnız kendi kurumuna ait audit_log kayıtlarını görür.
    - super_admin: tüm kurumların YALNIZ meta verilerini görür (kişisel veri içermez).
    """
    stmt = select(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit)
    if actor.role in ("school_admin", "school_staff"):
        if not actor.institution_id:
            return []
        stmt = stmt.where(AuditLog.institution_id == actor.institution_id)
    elif actor.role == "super_admin":
        pass
    else:
        return []

    rows = db.execute(stmt).scalars().all()
    results: List[Dict[str, Any]] = []
    for r in rows:
        try:
            meta = json.loads(r.metadata_json or "{}")
        except Exception:
            meta = {}
        if actor.role == "super_admin":
            # Kişisel veri sızdırmamak için super_admin'e yalnız operasyonel anahtarlar döner
            allowed_meta_keys = {"status", "role", "count", "version", "component_count", "mime_type", "reason"}
            meta = {k: v for k, v in meta.items() if k in allowed_meta_keys}

        results.append(
            {
                "id": r.id,
                "institution_id": r.institution_id,
                "actor_user_id": r.actor_user_id if actor.role != "super_admin" else None,
                "actor_role": r.actor_role,
                "action": r.action,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "metadata": meta,
                "ip_address": r.ip_address if actor.role != "super_admin" else None,
                "created_at": r.created_at.isoformat() if r.created_at else "",
            }
        )
    return results
