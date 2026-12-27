"""
Server-side AI model, provider API key, and system quota configuration service.

Ensures API keys and allowed model lists live strictly on the server (in system_settings
or .env fallback) and are never exposed to students, teachers, or parents.
"""

import json
import os
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.config import DEFAULT_MODEL, OLLAMA_API_BASE
from app.db.models import SystemSetting, User
from app.db.session import get_session_local, init_db
from app.services.audit_service import record_audit_event

SETTING_AI_CONFIG = "ai_config"
SETTING_QUOTA_DEFAULTS = "quota_defaults"
SETTING_PROVIDER_KEYS = "provider_api_keys"

DEFAULT_ALLOWED_MODELS = [
    "ollama/qwen2.5-coder:1.5b",
    "gemini/gemini-2.5-flash",
    "gemini/gemini-3.8-flash",
    "gpt-4o-mini",
    "claude-3-5-haiku-20241022",
]

DEFAULT_QUOTA_SETTINGS = {
    "student_daily_message_limit": 25,
    "student_daily_project_limit": 10,
    "institution_daily_message_limit": 500,
    "institution_daily_project_limit": 200,
    "individual_daily_message_limit": 20,
    "individual_daily_project_limit": 8,
}


def _read_setting_dict(db: Session, key: str) -> Dict[str, Any]:
    row = db.get(SystemSetting, key)
    if not row or not row.value_json:
        return {}
    try:
        parsed = json.loads(row.value_json)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _write_setting_dict(db: Session, key: str, value: Dict[str, Any], actor_id: Optional[str] = None) -> None:
    serialized = json.dumps(value, ensure_ascii=False)
    row = db.get(SystemSetting, key)
    if row:
        row.value_json = serialized
        row.updated_by = actor_id
    else:
        db.add(SystemSetting(key=key, value_json=serialized, updated_by=actor_id))
    db.flush()


def get_ai_config(db: Session) -> Dict[str, Any]:
    raw = _read_setting_dict(db, SETTING_AI_CONFIG)
    allowed = raw.get("allowed_models")
    if not isinstance(allowed, list) or not allowed:
        allowed = list(DEFAULT_ALLOWED_MODELS)
    default_model = str(raw.get("default_model") or DEFAULT_MODEL)
    if default_model not in allowed:
        allowed = [default_model] + allowed
    ollama_url = str(raw.get("ollama_url") or OLLAMA_API_BASE)
    return {
        "default_model": default_model,
        "allowed_models": allowed,
        "ollama_url": ollama_url,
    }


def get_quota_defaults(db: Session) -> Dict[str, int]:
    raw = _read_setting_dict(db, SETTING_QUOTA_DEFAULTS)
    return {
        "student_daily_message_limit": int(raw.get("student_daily_message_limit") or DEFAULT_QUOTA_SETTINGS["student_daily_message_limit"]),
        "student_daily_project_limit": int(raw.get("student_daily_project_limit") or DEFAULT_QUOTA_SETTINGS["student_daily_project_limit"]),
        "institution_daily_message_limit": int(raw.get("institution_daily_message_limit") or DEFAULT_QUOTA_SETTINGS["institution_daily_message_limit"]),
        "institution_daily_project_limit": int(raw.get("institution_daily_project_limit") or DEFAULT_QUOTA_SETTINGS["institution_daily_project_limit"]),
        "individual_daily_message_limit": int(raw.get("individual_daily_message_limit") or DEFAULT_QUOTA_SETTINGS["individual_daily_message_limit"]),
        "individual_daily_project_limit": int(raw.get("individual_daily_project_limit") or DEFAULT_QUOTA_SETTINGS["individual_daily_project_limit"]),
    }


def get_provider_keys_dict(db: Session) -> Dict[str, str]:
    raw = _read_setting_dict(db, SETTING_PROVIDER_KEYS)
    return {
        "gemini": str(raw.get("gemini") or os.getenv("GEMINI_API_KEY") or "").strip(),
        "openai": str(raw.get("openai") or os.getenv("OPENAI_API_KEY") or "").strip(),
        "anthropic": str(raw.get("anthropic") or os.getenv("ANTHROPIC_API_KEY") or "").strip(),
    }


def get_provider_key_from_db(model: str) -> Optional[str]:
    init_db()
    session_factory = get_session_local()
    with session_factory() as db:
        keys = get_provider_keys_dict(db)
    m_low = (model or "").lower()
    if "gemini" in m_low:
        return keys["gemini"] or None
    if "gpt" in m_low or "openai" in m_low:
        return keys["openai"] or None
    if "claude" in m_low or "anthropic" in m_low:
        return keys["anthropic"] or None
    return None


def _mask_key(secret: str) -> Optional[str]:
    if not secret:
        return None
    if len(secret) <= 8:
        return "••••••••"
    return f"{secret[:4]}••••••••{secret[-4:]}"


def resolve_server_model_and_key(db: Session) -> tuple[str, Optional[str], str]:
    """
    Öğrenci ve öğretmen model seçemez ve API anahtarı gönderemez;
    sunucu her zaman super_admin tarafından belirlenen aktif modeli ve sunucu anahtarını kullanır.
    """
    cfg = get_ai_config(db)
    chosen_model = cfg["default_model"]
    if chosen_model not in cfg["allowed_models"]:
        raise HTTPException(status_code=403, detail="Aktif yapay zeka modeli izinli listede değil.")

    keys = get_provider_keys_dict(db)
    m_low = chosen_model.lower()
    api_key: Optional[str] = None
    if "gemini" in m_low:
        api_key = keys["gemini"] or None
    elif "gpt" in m_low or "openai" in m_low:
        api_key = keys["openai"] or None
    elif "claude" in m_low or "anthropic" in m_low:
        api_key = keys["anthropic"] or None

    return chosen_model, api_key, cfg["ollama_url"]


def get_public_models_response() -> Dict[str, Any]:
    """Kimliği doğrulanmış kullanıcılara sunulan (anahtarsız, yalnız izinli) model özeti."""
    init_db()
    session_factory = get_session_local()
    with session_factory() as db:
        cfg = get_ai_config(db)

    allowed_items = [
        {
            "id": mid,
            "name": mid,
            "provider": "local" if mid.startswith("ollama/") else "cloud",
        }
        for mid in cfg["allowed_models"]
    ]
    return {
        "default_model": cfg["default_model"],
        "local_models": [m for m in allowed_items if m["provider"] == "local"],
        "cloud_models": [m for m in allowed_items if m["provider"] == "cloud"],
        "server_managed": True,
    }


def get_super_admin_settings_view(db: Session) -> Dict[str, Any]:
    from ai_service import get_all_available_models

    cfg = get_ai_config(db)
    quotas = get_quota_defaults(db)
    keys = get_provider_keys_dict(db)
    catalog = get_all_available_models(ollama_url=cfg["ollama_url"], gemini_api_key=keys["gemini"] or None)

    return {
        "default_model": cfg["default_model"],
        "allowed_models": cfg["allowed_models"],
        "ollama_url": cfg["ollama_url"],
        "quotas": quotas,
        "provider_keys_status": {
            "gemini": {"configured": bool(keys["gemini"]), "masked": _mask_key(keys["gemini"])},
            "openai": {"configured": bool(keys["openai"]), "masked": _mask_key(keys["openai"])},
            "anthropic": {"configured": bool(keys["anthropic"]), "masked": _mask_key(keys["anthropic"])},
        },
        "catalog": {
            "ollama_active": catalog.get("ollama_active", False),
            "local_models": catalog.get("local_models", []),
            "cloud_models": catalog.get("cloud_models", []),
        },
    }


def update_super_admin_settings(
    db: Session,
    actor: User,
    default_model: Optional[str] = None,
    allowed_models: Optional[List[str]] = None,
    ollama_url: Optional[str] = None,
    quotas: Optional[Dict[str, int]] = None,
    provider_keys: Optional[Dict[str, Optional[str]]] = None,
    ip_address: Optional[str] = None,
) -> Dict[str, Any]:
    cfg = get_ai_config(db)
    if allowed_models is not None:
        cleaned = [m.strip() for m in allowed_models if m and m.strip()]
        if not cleaned:
            raise HTTPException(status_code=400, detail="En az bir izinli AI modeli seçilmelidir.")
        cfg["allowed_models"] = cleaned

    if default_model is not None and default_model.strip():
        dm = default_model.strip()
        if dm not in cfg["allowed_models"]:
            cfg["allowed_models"].insert(0, dm)
        cfg["default_model"] = dm
    elif cfg["default_model"] not in cfg["allowed_models"]:
        cfg["default_model"] = cfg["allowed_models"][0]

    if ollama_url is not None and ollama_url.strip():
        cfg["ollama_url"] = ollama_url.strip()

    _write_setting_dict(db, SETTING_AI_CONFIG, cfg, actor_id=actor.id)

    if quotas is not None:
        cur_q = get_quota_defaults(db)
        for k in (
            "student_daily_message_limit",
            "student_daily_project_limit",
            "institution_daily_message_limit",
            "institution_daily_project_limit",
            "individual_daily_message_limit",
            "individual_daily_project_limit",
        ):
            if k in quotas and quotas[k] is not None:
                val = int(quotas[k])
                if val < 1:
                    raise HTTPException(status_code=400, detail="Kota değerleri en az 1 olmalıdır.")
                cur_q[k] = val
        _write_setting_dict(db, SETTING_QUOTA_DEFAULTS, cur_q, actor_id=actor.id)

    if provider_keys is not None:
        stored_keys = _read_setting_dict(db, SETTING_PROVIDER_KEYS)
        for provider in ("gemini", "openai", "anthropic"):
            if provider in provider_keys and provider_keys[provider] is not None:
                # Boş string gönderilirse anahtarı temizler; doluysa günceller
                stored_keys[provider] = provider_keys[provider].strip()  # type: ignore[union-attr]
        _write_setting_dict(db, SETTING_PROVIDER_KEYS, stored_keys, actor_id=actor.id)

    record_audit_event(
        db=db,
        action="settings.update",
        actor=actor,
        target_type="system_settings",
        target_id="global",
        metadata={"status": "updated"},
        ip_address=ip_address,
    )
    db.commit()
    return get_super_admin_settings_view(db)
