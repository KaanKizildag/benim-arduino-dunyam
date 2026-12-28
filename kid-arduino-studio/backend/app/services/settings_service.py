"""
Server-side cloud AI model, provider API key, and system quota configuration service.

API keys live strictly on the server (in system_settings or .env fallback) and are never
exposed to students, teachers, or parents. Models are dynamically discovered from the
configured cloud providers (Gemini, OpenAI, Anthropic) based on the active tokens.
"""

import json
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.config import DEFAULT_MODEL, read_env_value
from app.db.models import SystemSetting, User
from app.db.session import get_session_local, init_db
from app.services.audit_service import record_audit_event

SETTING_AI_CONFIG = "ai_config"
SETTING_QUOTA_DEFAULTS = "quota_defaults"
SETTING_PROVIDER_KEYS = "provider_api_keys"

SUPPORTED_PROVIDERS = ("gemini", "openai", "anthropic")

DEFAULT_QUOTA_SETTINGS = {
    "student_daily_message_limit": 25,
    "student_daily_project_limit": 10,
    "institution_daily_message_limit": 500,
    "institution_daily_project_limit": 200,
    "individual_daily_message_limit": 20,
    "individual_daily_project_limit": 8,
}


def _is_disallowed_local_model(model_id: str) -> bool:
    low = (model_id or "").strip().lower()
    return low.startswith("ollama/") or low.startswith("ollama_chat/") or low == "local"


def _provider_for_model(model_id: str) -> Optional[str]:
    m_low = (model_id or "").lower()
    if "gemini" in m_low:
        return "gemini"
    if any(k in m_low for k in ("gpt", "openai", "o1", "o3", "o4", "chatgpt")):
        return "openai"
    if "claude" in m_low or "anthropic" in m_low:
        return "anthropic"
    return None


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
    default_model = str(raw.get("default_model") or DEFAULT_MODEL).strip()
    if _is_disallowed_local_model(default_model):
        default_model = ""
    return {
        "default_model": default_model,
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
    env_map = {
        "gemini": "GEMINI_API_KEY",
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
    }
    resolved: Dict[str, str] = {}
    for provider in SUPPORTED_PROVIDERS:
        if provider in raw:
            resolved[provider] = str(raw.get(provider) or "").strip()
        else:
            resolved[provider] = read_env_value(env_map[provider])
    return resolved


def get_provider_key_from_db(model: str) -> Optional[str]:
    init_db()
    session_factory = get_session_local()
    with session_factory() as db:
        keys = get_provider_keys_dict(db)
    provider = _provider_for_model(model)
    if provider:
        return keys.get(provider) or None
    return None


def _mask_key(secret: str) -> Optional[str]:
    if not secret:
        return None
    if len(secret) <= 8:
        return "••••••••"
    return f"{secret[:4]}••••••••{secret[-4:]}"


def resolve_server_model_and_key(db: Session) -> tuple[str, Optional[str]]:
    """
    Sunucu her zaman sistem yöneticisi tarafından belirlenen aktif bulut modelini
    ve ilgili sağlayıcı API anahtarını kullanır.
    """
    cfg = get_ai_config(db)
    keys = get_provider_keys_dict(db)
    chosen_model = cfg["default_model"]

    if not chosen_model or _is_disallowed_local_model(chosen_model):
        raise HTTPException(
            status_code=503,
            detail="Aktif yapay zeka modeli henüz ayarlanmamış. Lütfen Sistem Yönetimi ekranından API anahtarı girip model seçin.",
        )

    provider = _provider_for_model(chosen_model)
    api_key = keys.get(provider) if provider else None
    return chosen_model, (api_key or None)


def get_public_models_response() -> Dict[str, Any]:
    """Kimliği doğrulanmış kullanıcılara sunulan aktif model özeti."""
    init_db()
    session_factory = get_session_local()
    with session_factory() as db:
        cfg = get_ai_config(db)

    default_model = cfg["default_model"]
    cloud_models = (
        [{"id": default_model, "name": default_model, "provider": _provider_for_model(default_model) or "cloud"}]
        if default_model
        else []
    )
    return {
        "default_model": default_model,
        "cloud_models": cloud_models,
        "server_managed": True,
    }


def fetch_models_for_keys(
    db: Session,
    override_keys: Optional[Dict[str, Optional[str]]] = None,
    force_refresh: bool = True,
) -> Dict[str, Any]:
    """
    Kayıtlı veya arayüzde girilen sağlayıcı token'ları için kullanılabilir modelleri
    ilgili bulut API'lerinden canlı olarak getirir.
    """
    from ai_service import get_all_available_models

    effective_keys = get_provider_keys_dict(db)
    if override_keys:
        for provider in SUPPORTED_PROVIDERS:
            if provider in override_keys and override_keys[provider] is not None:
                effective_keys[provider] = str(override_keys[provider]).strip()

    catalog = get_all_available_models(
        gemini_api_key=effective_keys["gemini"] or None,
        openai_api_key=effective_keys["openai"] or None,
        anthropic_api_key=effective_keys["anthropic"] or None,
        force_refresh=force_refresh,
    )
    return {
        "models": catalog.get("cloud_models", []),
        "by_provider": catalog.get("by_provider", {}),
        "errors": catalog.get("errors", {}),
        "configured_providers": [p for p in SUPPORTED_PROVIDERS if bool(effective_keys.get(p))],
    }


def get_super_admin_settings_view(db: Session, force_refresh_models: bool = False) -> Dict[str, Any]:
    cfg = get_ai_config(db)
    quotas = get_quota_defaults(db)
    keys = get_provider_keys_dict(db)
    fetched = fetch_models_for_keys(db, override_keys=None, force_refresh=force_refresh_models)

    available_models: List[Dict[str, Any]] = fetched["models"]
    default_model = cfg["default_model"]
    # Kayıtlı modelin sağlayıcısında artık anahtar yoksa ama başka kullanılabilir model varsa ilkini öner
    available_ids = {m["id"] for m in available_models}
    if available_models and default_model not in available_ids:
        default_provider = _provider_for_model(default_model)
        if not default_model or not default_provider or not keys.get(default_provider):
            default_model = available_models[0]["id"]

    return {
        "default_model": default_model,
        "quotas": quotas,
        "provider_keys_status": {
            provider: {
                "configured": bool(keys[provider]),
                "masked": _mask_key(keys[provider]),
            }
            for provider in SUPPORTED_PROVIDERS
        },
        "available_models": available_models,
        "models_by_provider": fetched["by_provider"],
        "provider_errors": fetched["errors"],
    }


def update_super_admin_settings(
    db: Session,
    actor: User,
    default_model: Optional[str] = None,
    quotas: Optional[Dict[str, int]] = None,
    provider_keys: Optional[Dict[str, Optional[str]]] = None,
    ip_address: Optional[str] = None,
) -> Dict[str, Any]:
    if provider_keys is not None:
        stored_keys = _read_setting_dict(db, SETTING_PROVIDER_KEYS)
        for provider in SUPPORTED_PROVIDERS:
            if provider in provider_keys and provider_keys[provider] is not None:
                stored_keys[provider] = str(provider_keys[provider]).strip()
        _write_setting_dict(db, SETTING_PROVIDER_KEYS, stored_keys, actor_id=actor.id)

    cfg = get_ai_config(db)
    if default_model is not None:
        dm = default_model.strip()
        if dm and _is_disallowed_local_model(dm):
            raise HTTPException(status_code=400, detail="Yerel model desteği aktif değildir. Lütfen bulut modeli seçin.")
        cfg["default_model"] = dm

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
    return get_super_admin_settings_view(db, force_refresh_models=bool(provider_keys))
