"""
SQLAlchemy 2.x engine & session management with SQLite foreign-key enforcement.
"""

import os
from typing import Generator, Optional
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


_ENGINE: Optional[Engine] = None
_SESSION_LOCAL: Optional[sessionmaker[Session]] = None
_CURRENT_DB_URL: Optional[str] = None


def _ensure_sqlite_parent_dir(db_url: str) -> None:
    if db_url.startswith("sqlite:///") and ":memory:" not in db_url:
        raw_path = db_url.replace("sqlite:///", "", 1)
        parent = os.path.dirname(os.path.abspath(raw_path))
        if parent:
            os.makedirs(parent, exist_ok=True)


def _attach_sqlite_pragmas(engine: Engine, db_url: str) -> None:
    if db_url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()


def resolve_database_url(explicit_url: Optional[str] = None) -> str:
    from app.config import BACKEND_DIR, DATABASE_URL

    url = explicit_url or os.getenv("DATABASE_URL") or DATABASE_URL
    # Göreceli SQLite yollarını (sqlite:///./data/...) çalışma dizinine değil backend/ dizinine sabitle
    if url.startswith("sqlite:///./") or url.startswith("sqlite:///.\\"):
        rel_path = url[len("sqlite:///./"):]
        abs_path = os.path.abspath(os.path.join(BACKEND_DIR, rel_path)).replace("\\", "/")
        return f"sqlite:///{abs_path}"
    return url


def reset_db_engine(explicit_url: Optional[str] = None) -> Engine:
    """Rebuilds the engine and session factory (useful in tests or CLI overrides)."""
    global _ENGINE, _SESSION_LOCAL, _CURRENT_DB_URL
    if _ENGINE is not None:
        _ENGINE.dispose()

    url = resolve_database_url(explicit_url)
    _ensure_sqlite_parent_dir(url)
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    _ENGINE = create_engine(url, connect_args=connect_args, future=True)
    _attach_sqlite_pragmas(_ENGINE, url)
    _SESSION_LOCAL = sessionmaker(bind=_ENGINE, autoflush=False, autocommit=False, expire_on_commit=False, class_=Session)
    _CURRENT_DB_URL = url
    return _ENGINE


def get_engine() -> Engine:
    global _ENGINE, _CURRENT_DB_URL
    desired = resolve_database_url()
    if _ENGINE is None or _CURRENT_DB_URL != desired:
        return reset_db_engine(desired)
    return _ENGINE


def get_session_local() -> sessionmaker[Session]:
    global _SESSION_LOCAL
    get_engine()
    assert _SESSION_LOCAL is not None
    return _SESSION_LOCAL


def get_db() -> Generator[Session, None, None]:
    session_factory = get_session_local()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Creates all tables if they do not exist yet."""
    import app.db.models  # noqa: F401
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
