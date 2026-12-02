"""
Uygulama genelinde merkezi konfigürasyon ve ortam değişkenleri yönetimi.
"""

import os
import secrets
from typing import List, Optional
from dotenv import load_dotenv

load_dotenv()

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(BACKEND_DIR, "data")

OLLAMA_API_BASE = os.getenv("OLLAMA_API_BASE") or os.getenv("OLLAMA_URL") or "http://127.0.0.1:11434"
OLLAMA_BASE_URL = OLLAMA_API_BASE
DEFAULT_MODEL = os.getenv("LLM_MODEL") or "gemini/gemini-2.5-flash"
PORT = int(os.getenv("PORT") or "8001")
ARDUINO_CLI_PATH = os.getenv("ARDUINO_CLI_PATH") or "arduino-cli"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or ""
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY") or ""
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY") or ""

# Veritabanı ve medya dizini (web kökü dışında)
DEFAULT_SQLITE_PATH = os.path.join(DEFAULT_DATA_DIR, "kid_arduino.db").replace("\\", "/")
DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{DEFAULT_SQLITE_PATH}"
MEDIA_STORAGE_DIR = os.getenv("MEDIA_STORAGE_DIR") or os.path.join(DEFAULT_DATA_DIR, "media_vault")

# Güvenlik ayarları (Kod içinde sabit parola tutulmaz; geliştirme ortamında geçici rastgele imza üretilir)
_RUNTIME_EPHEMERAL_SECRET = secrets.token_urlsafe(48)


def get_jwt_secret_key() -> str:
    env_secret = (os.getenv("JWT_SECRET_KEY") or "").strip()
    return env_secret if env_secret else _RUNTIME_EPHEMERAL_SECRET


COOKIE_SECURE = (os.getenv("COOKIE_SECURE") or "false").strip().lower() in ("1", "true", "yes")
SESSION_COOKIE_NAME = "kid_arduino_session"
CSRF_COOKIE_NAME = "kid_arduino_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"
SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS") or str(3600 * 12))


def get_cors_allowed_origins() -> List[str]:
    raw = os.getenv("CORS_ALLOWED_ORIGINS") or "http://localhost:5173,http://127.0.0.1:5173"
    origins = [item.strip() for item in raw.split(",") if item.strip() and item.strip() != "*"]
    return origins or ["http://localhost:5173", "http://127.0.0.1:5173"]


def get_api_key_for_model(model: str, explicit_key: Optional[str] = None) -> Optional[str]:
    """
    Model adına göre doğru sağlayıcı API anahtarını döner.
    Önce veritabanındaki sunucu tarafı system_settings anahtarlarını kontrol eder,
    yoksa .env değişkenlerine başvurur.
    """
    if explicit_key and explicit_key.strip():
        return explicit_key.strip()

    # Sunucu tarafı system_settings tablosunda kayıtlı anahtar varsa kullan
    try:
        from app.services.settings_service import get_provider_key_from_db
        db_key = get_provider_key_from_db(model)
        if db_key:
            return db_key
    except Exception:
        pass

    model_lower = (model or "").lower()
    if "gemini" in model_lower:
        return os.getenv("GEMINI_API_KEY") or None
    if "gpt" in model_lower or "openai" in model_lower:
        return os.getenv("OPENAI_API_KEY") or None
    if "claude" in model_lower or "anthropic" in model_lower:
        return os.getenv("ANTHROPIC_API_KEY") or None
    return None
