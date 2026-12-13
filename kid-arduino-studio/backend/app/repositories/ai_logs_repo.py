"""
Repository for recording and retrieving AI request/response logs in SQLite (SQLAlchemy 2.x).
"""

from contextvars import ContextVar
import json
import time
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import delete, desc, select
from sqlalchemy.orm import Session

from app.db.models import AILog
from app.db.session import get_session_local, init_db
from schemas import AILogEntry

_CURRENT_INSTITUTION_ID: ContextVar[Optional[str]] = ContextVar("ai_log_institution_id", default=None)
_CURRENT_USER_ID: ContextVar[Optional[str]] = ContextVar("ai_log_user_id", default=None)


def set_ai_log_actor_context(institution_id: Optional[str], user_id: Optional[str]) -> None:
    _CURRENT_INSTITUTION_ID.set(institution_id)
    _CURRENT_USER_ID.set(user_id)


def clear_ai_log_actor_context() -> None:
    _CURRENT_INSTITUTION_ID.set(None)
    _CURRENT_USER_ID.set(None)


def _row_to_entry(row: AILog) -> AILogEntry:
    processed = None
    if row.processed_output_json:
        try:
            processed = json.loads(row.processed_output_json)
        except Exception:
            processed = None
    notes: List[str] = []
    if row.notes_json:
        try:
            parsed_notes = json.loads(row.notes_json)
            if isinstance(parsed_notes, list):
                notes = [str(n) for n in parsed_notes]
        except Exception:
            notes = []

    return AILogEntry(
        id=row.id,
        institution_id=row.institution_id,
        user_id=row.user_id,
        timestamp=row.timestamp,
        stage=row.stage,
        model=row.model,
        provider=row.provider,
        duration_ms=row.duration_ms,
        status=row.status,
        user_goal=row.user_goal,
        system_prompt=row.system_prompt,
        user_prompt=row.user_prompt,
        raw_response=row.raw_response,
        processed_output=processed,
        notes=notes,
        prompt_tokens=row.prompt_tokens,
        completion_tokens=row.completion_tokens,
        total_tokens=row.total_tokens,
    )


def record_ai_log(
    stage: str,
    model: str,
    provider: str,
    duration_ms: int,
    status: str,
    user_goal: str,
    system_prompt: str,
    user_prompt: str,
    raw_response: str,
    processed_output: Optional[Dict[str, Any]] = None,
    notes: Optional[List[str]] = None,
    prompt_tokens: Optional[int] = None,
    completion_tokens: Optional[int] = None,
    total_tokens: Optional[int] = None,
    institution_id: Optional[str] = None,
    user_id: Optional[str] = None,
    db: Optional[Session] = None,
) -> AILogEntry:
    """Records an AI request/response pair into SQLite."""
    tot = total_tokens
    if tot is None and (prompt_tokens is not None or completion_tokens is not None):
        tot = (prompt_tokens or 0) + (completion_tokens or 0)

    eff_inst = institution_id if institution_id is not None else _CURRENT_INSTITUTION_ID.get()
    eff_user = user_id if user_id is not None else _CURRENT_USER_ID.get()

    log_id = f"log_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}"
    ts = time.strftime("%d.%m.%Y %H:%M:%S")

    entry = AILogEntry(
        id=log_id,
        institution_id=eff_inst,
        user_id=eff_user,
        timestamp=ts,
        stage=stage,
        model=model,
        provider=provider,
        duration_ms=duration_ms,
        status=status,
        user_goal=user_goal,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        raw_response=raw_response,
        processed_output=processed_output,
        notes=notes or [],
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=tot,
    )

    try:
        init_db()
        row = AILog(
            id=log_id,
            institution_id=eff_inst,
            user_id=eff_user,
            timestamp=ts,
            stage=stage,
            model=model,
            provider=provider,
            duration_ms=duration_ms,
            status=status,
            user_goal=user_goal,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            raw_response=raw_response,
            processed_output_json=json.dumps(processed_output, ensure_ascii=False) if processed_output is not None else None,
            notes_json=json.dumps(notes or [], ensure_ascii=False),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=tot,
        )
        if db is not None:
            db.add(row)
            db.flush()
        else:
            session_factory = get_session_local()
            with session_factory() as local_db:
                local_db.add(row)
                local_db.commit()
    except Exception as exc:
        print(f"[AI Log] Veritabanı yazma hatası: {exc}")

    return entry


def get_ai_logs(
    institution_id: Optional[str] = None,
    redact_prompts: bool = False,
    limit: int = 100,
    db: Optional[Session] = None,
) -> List[AILogEntry]:
    init_db()

    def _query(session: Session) -> List[AILogEntry]:
        stmt = select(AILog).order_by(desc(AILog.created_at)).limit(limit)
        if institution_id is not None:
            stmt = stmt.where(AILog.institution_id == institution_id)
        rows = session.execute(stmt).scalars().all()
        entries = [_row_to_entry(r) for r in rows]
        if redact_prompts:
            # super_admin kişisel/proje içeriği göremez; yalnız meta istatistik/model/durum görür
            for e in entries:
                e.user_goal = "[GİZLENDİ - KVKK/İzolasyon]"
                e.user_prompt = "[GİZLENDİ]"
                e.raw_response = "[GİZLENDİ]"
                e.processed_output = None
        return entries

    if db is not None:
        return _query(db)
    session_factory = get_session_local()
    with session_factory() as local_db:
        return _query(local_db)


def clear_ai_logs(institution_id: Optional[str] = None, db: Optional[Session] = None) -> bool:
    init_db()

    def _delete(session: Session) -> None:
        stmt = delete(AILog)
        if institution_id is not None:
            stmt = stmt.where(AILog.institution_id == institution_id)
        session.execute(stmt)

    if db is not None:
        _delete(db)
        db.flush()
        return True

    session_factory = get_session_local()
    with session_factory() as local_db:
        _delete(local_db)
        local_db.commit()
    return True
