"""
KVKK Parent Consent, Protected Media Upload/Stream, and In-App Notifications Router.
"""

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, require_role
from app.db.models import User
from app.db.session import get_db
from app.services.media_service import (
    KVKK_CONSENT_VERSION,
    KVKK_DEFAULT_CONSENT_TEXT,
    grant_parent_consent,
    list_parent_children_and_consents,
    list_project_media_for_actor,
    list_user_notifications,
    mark_notification_read,
    resolve_authorized_media_file,
    revoke_parent_consent,
    upload_project_media,
)

router = APIRouter(tags=["consent_and_media"])


class GrantConsentRequest(BaseModel):
    student_id: str
    consent_version: str = KVKK_CONSENT_VERSION
    consent_text: str = KVKK_DEFAULT_CONSENT_TEXT


def _client_ip(request: Request) -> Optional[str]:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


@router.get("/api/parent/children")
def get_parent_children_endpoint(
    actor: User = Depends(require_role("parent")),
    db: Session = Depends(get_db),
):
    return list_parent_children_and_consents(db, actor)


@router.post("/api/parent/consents")
def grant_consent_endpoint(
    req: GrantConsentRequest,
    request: Request,
    actor: User = Depends(require_role("parent")),
    db: Session = Depends(get_db),
):
    return grant_parent_consent(
        db=db,
        parent=actor,
        student_id=req.student_id,
        consent_version=req.consent_version,
        consent_text=req.consent_text,
        ip_address=_client_ip(request),
    )


@router.post("/api/parent/consents/{student_id}/revoke")
def revoke_consent_endpoint(
    student_id: str,
    request: Request,
    actor: User = Depends(require_role("parent")),
    db: Session = Depends(get_db),
):
    return revoke_parent_consent(
        db=db,
        parent=actor,
        student_id=student_id,
        ip_address=_client_ip(request),
    )


@router.post("/api/projects/{project_id}/media")
async def upload_media_endpoint(
    project_id: str,
    request: Request,
    file: UploadFile = File(...),
    caption: Optional[str] = Form(default=None),
    actor: User = Depends(require_role("teacher", "school_admin", "school_staff", "student", "parent")),
    db: Session = Depends(get_db),
):
    return await upload_project_media(
        db=db,
        actor=actor,
        project_id=project_id,
        upload_file=file,
        caption=caption,
        ip_address=_client_ip(request),
    )


@router.get("/api/projects/{project_id}/media")
def list_project_media_endpoint(
    project_id: str,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_project_media_for_actor(db, actor, project_id)


@router.get("/api/media/{media_id}/stream")
def stream_media_endpoint(
    media_id: str,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    file_path, media_row = resolve_authorized_media_file(db, actor, media_id)
    return FileResponse(
        path=file_path,
        media_type=media_row.mime_type,
        headers={
            "Cache-Control": "private, no-store, max-age=0",
            "Content-Disposition": f'inline; filename="{media_row.id}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/api/notifications")
def list_notifications_endpoint(
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_user_notifications(db, actor)


@router.post("/api/notifications/{notification_id}/read")
def mark_notification_read_endpoint(
    notification_id: str,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return mark_notification_read(db, actor, notification_id)


@router.post("/api/notifications/read-all")
def mark_all_notifications_read_endpoint(
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from sqlalchemy import update
    from app.db.models import Notification

    if actor.role != "super_admin":
        is_ind = actor.account_type == "individual" and actor.institution_id is None
        if is_ind:
            db.execute(
                update(Notification)
                .where(
                    Notification.institution_id.is_(None),
                    Notification.recipient_user_id == actor.id,
                    Notification.is_read.is_(False),
                )
                .values(is_read=True)
            )
            db.commit()
        elif actor.institution_id:
            db.execute(
                update(Notification)
                .where(
                    Notification.institution_id == actor.institution_id,
                    Notification.recipient_user_id == actor.id,
                    Notification.is_read.is_(False),
                )
                .values(is_read=True)
            )
            db.commit()
    return {"marked_all_read": True}

