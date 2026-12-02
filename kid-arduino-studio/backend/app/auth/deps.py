"""
Centralized FastAPI dependencies for authentication, CSRF protection, role checks,
and WebSocket session validation.
"""

from datetime import datetime, timezone
from typing import Callable, Optional, Sequence

from fastapi import Depends, HTTPException, Request, WebSocket
from sqlalchemy.orm import Session

from app.auth.security import decode_jwt_token
from app.config import CSRF_HEADER_NAME, SESSION_COOKIE_NAME
from app.db.models import Institution, User, UserSession
from app.db.session import get_db
from app.repositories.ai_logs_repo import set_ai_log_actor_context

SAFE_HTTP_METHODS = ("GET", "HEAD", "OPTIONS", "TRACE")


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _extract_token_from_headers_or_cookie(
    cookie_token: Optional[str],
    auth_header: Optional[str],
) -> tuple[Optional[str], bool]:
    """Returns (jwt_token, is_cookie_auth)."""
    if auth_header and auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip(), False
    if cookie_token:
        return cookie_token.strip(), True
    return None, False


def _validate_token_and_load_user(
    db: Session,
    token: Optional[str],
) -> tuple[User, UserSession]:
    if not token:
        raise HTTPException(status_code=401, detail="Bu işlem için giriş yapmanız gerekiyor.")

    payload = decode_jwt_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Oturum süreniz dolmuş veya geçersiz. Lütfen tekrar giriş yapın.")

    user_id = payload.get("sub")
    session_id = payload.get("sid")
    if not user_id or not session_id:
        raise HTTPException(status_code=401, detail="Geçersiz oturum bilgisi.")

    sess = db.get(UserSession, session_id)
    now = datetime.now(timezone.utc)
    if not sess or sess.user_id != user_id or sess.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Oturumunuz sonlandırılmış. Lütfen tekrar giriş yapın.")

    exp_utc = _as_utc(sess.expires_at)
    if exp_utc and exp_utc <= now:
        raise HTTPException(status_code=401, detail="Oturum süreniz doldu. Lütfen tekrar giriş yapın.")

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Kullanıcı hesabı aktif değil.")

    if user.institution_id:
        inst = db.get(Institution, user.institution_id)
        if not inst or inst.status != "active":
            raise HTTPException(status_code=403, detail="Kurum hesabı askıya alınmış durumda.")

    return user, sess


def get_current_session_and_user(
    request: Request,
    db: Session = Depends(get_db),
) -> tuple[User, UserSession]:
    cookie_tok = request.cookies.get(SESSION_COOKIE_NAME)
    auth_hdr = request.headers.get("Authorization")
    token, is_cookie_auth = _extract_token_from_headers_or_cookie(cookie_tok, auth_hdr)

    user, sess = _validate_token_and_load_user(db, token)

    # Durum değiştiren (mutating) cookie tabanlı isteklerde senkronize CSRF kontrolü
    if is_cookie_auth and request.method.upper() not in SAFE_HTTP_METHODS:
        csrf_hdr = (request.headers.get(CSRF_HEADER_NAME) or "").strip()
        if not csrf_hdr or csrf_hdr != sess.csrf_token:
            raise HTTPException(
                status_code=403,
                detail="Güvenlik doğrulaması (CSRF) başarısız oldu. Lütfen sayfayı yenileyip tekrar deneyin.",
            )

    set_ai_log_actor_context(user.institution_id, user.id)
    return user, sess


def get_current_user(
    pair: tuple[User, UserSession] = Depends(get_current_session_and_user),
) -> User:
    return pair[0]


def require_role(*allowed_roles: str) -> Callable[[User], User]:
    allowed_set: Sequence[str] = tuple(allowed_roles)

    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_set:
            raise HTTPException(
                status_code=403,
                detail="Bu işlem için yetkiniz bulunmuyor.",
            )
        return user

    return _checker


def authenticate_websocket(websocket: WebSocket, db: Session) -> Optional[User]:
    """
    WebSocket bağlantıları (/ws/serial) için cookie veya query ?token= üzerinden
    oturum ve kurum aktifliği doğrulaması yapar.
    """
    cookie_tok = websocket.cookies.get(SESSION_COOKIE_NAME)
    query_tok = websocket.query_params.get("token")
    auth_hdr = websocket.headers.get("authorization")
    token = cookie_tok or query_tok
    if not token and auth_hdr and auth_hdr.lower().startswith("bearer "):
        token = auth_hdr[7:].strip()

    try:
        user, _ = _validate_token_and_load_user(db, token)
        return user
    except HTTPException:
        return None
