"""
KVKK Parent Consent, Media Sanitization (MIME magic-byte validation, EXIF/GPS stripping,
random storage keys outside web root), and In-App Notification service.
"""

from datetime import datetime, timezone
import io
import os
import uuid
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.db.models import Consent, Media, Notification, ParentStudent, Project, User, utcnow
from app.repositories.scoped_repo import ScopedRepository
from app.services.audit_service import record_audit_event

KVKK_CONSENT_VERSION = "kvkk-v1.0"
KVKK_DEFAULT_CONSENT_TEXT = (
    "6698 sayılı Kişisel Verilerin Korunması Kanunu (KVKK) kapsamında; velisi bulunduğum öğrencinin "
    "Kid Arduino Studio atölyesinde hazırladığı elektronik devre projelerine ait fotoğraf ve videoların "
    "yalnızca ilgili sınıf öğretmeni, okul yönetimi ve şahsım (veli) tarafından görüntülenmek üzere, "
    "konum/EXIF verileri temizlenerek ve herkese açık bağlantı oluşturulmadan güvenli ortamda "
    "saklanmasına açık rıza veriyorum. Bu rızayı dilediğim an geri çekebileceğimi biliyorum."
)
KVKK_INDIVIDUAL_CONSENT_TEXT = (
    "6698 sayılı Kişisel Verilerin Korunması Kanunu (KVKK) kapsamında; velisi bulunduğum öğrencinin "
    "Kid Arduino Studio bireysel atölyesinde hazırladığı elektronik devre projelerine ait fotoğraf ve videoların "
    "yalnızca öğrencinin kendi hesabı ve eşleşmiş velisi (şahsım) tarafından görüntülenmek üzere, "
    "konum/EXIF verileri temizlenerek ve herkese açık bağlantı oluşturulmadan güvenli ortamda "
    "saklanmasına açık rıza veriyorum. Bu rızayı dilediğim an geri çekebileceğimi biliyorum."
)

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_VIDEO_BYTES = 50 * 1024 * 1024  # 50 MB

ALLOWED_MIME_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
}


def get_media_storage_dir() -> str:
    raw = os.getenv("MEDIA_STORAGE_DIR")
    if not raw:
        from app.config import MEDIA_STORAGE_DIR
        raw = MEDIA_STORAGE_DIR
    abs_dir = os.path.abspath(raw)
    os.makedirs(abs_dir, exist_ok=True)
    return abs_dir


def detect_mime_from_magic_bytes(data: bytes) -> Optional[str]:
    """İstemcinin gönderdiği Content-Type yerine gerçek dosya imzasını (magic bytes) doğrular."""
    if len(data) < 12:
        return None
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[4:8] == b"ftyp":
        return "video/mp4"
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    return None


def strip_image_exif_and_reencode(data: bytes, mime_type: str) -> bytes:
    """
    Görseldeki tüm EXIF, GPS koordinatı, kamera seri numarası ve XMP meta verilerini
    temizleyerek yeni piksel tamponundan yeniden kodlar.
    """
    try:
        with Image.open(io.BytesIO(data)) as img:
            transposed = ImageOps.exif_transpose(img)
            out_buf = io.BytesIO()
            if mime_type == "image/jpeg":
                clean_rgb = transposed.convert("RGB")
                clean_copy = Image.frombytes("RGB", clean_rgb.size, clean_rgb.tobytes())
                clean_copy.save(out_buf, format="JPEG", quality=88, optimize=True)
            else:
                mode = "RGBA" if transposed.mode in ("RGBA", "LA", "P") else "RGB"
                converted = transposed.convert(mode)
                clean_copy = Image.frombytes(mode, converted.size, converted.tobytes())
                clean_copy.save(out_buf, format="PNG", optimize=True)
            return out_buf.getvalue()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Görsel dosyası doğrulanamadı veya bozuk: {exc}")


# ------------------------------------------------------------------
# KVKK Rıza İşlemleri (Veli)
# ------------------------------------------------------------------

def _is_individual_user(user: User) -> bool:
    return user.account_type == "individual" and user.institution_id is None


def list_parent_children_and_consents(db: Session, parent: User) -> Dict[str, Any]:
    if parent.role != "parent":
        raise HTTPException(status_code=403, detail="Bu ekran yalnızca veliler içindir.")

    is_ind = _is_individual_user(parent)
    if not is_ind and not parent.institution_id:
        raise HTTPException(status_code=403, detail="Bu ekran yalnızca veliler içindir.")

    if is_ind:
        links = db.execute(
            select(ParentStudent).where(
                ParentStudent.institution_id.is_(None),
                ParentStudent.parent_id == parent.id,
            )
        ).scalars().all()
    else:
        links = db.execute(
            select(ParentStudent).where(
                ParentStudent.institution_id == parent.institution_id,
                ParentStudent.parent_id == parent.id,
            )
        ).scalars().all()

    children = []
    for lnk in links:
        stu = db.get(User, lnk.student_id)
        if not stu or stu.role != "student":
            continue
        if is_ind:
            if stu.institution_id is not None or stu.account_type != "individual":
                continue
            consent = db.execute(
                select(Consent).where(
                    Consent.institution_id.is_(None),
                    Consent.parent_id == parent.id,
                    Consent.student_id == stu.id,
                )
            ).scalar_one_or_none()
        else:
            if stu.institution_id != parent.institution_id:
                continue
            consent = db.execute(
                select(Consent).where(
                    Consent.institution_id == parent.institution_id,
                    Consent.parent_id == parent.id,
                    Consent.student_id == stu.id,
                )
            ).scalar_one_or_none()

        children.append(
            {
                "student_id": stu.id,
                "display_name": stu.display_name,
                "username": stu.username if is_ind else None,
                "avatar": stu.avatar,
                "account_type": stu.account_type or "institutional",
                "relation_label": lnk.relation_label,
                "consent_active": bool(consent and consent.is_active),
                "consent_version": consent.consent_version if consent else None,
                "accepted_at": consent.accepted_at.isoformat() if (consent and consent.accepted_at) else None,
                "revoked_at": consent.revoked_at.isoformat() if (consent and consent.revoked_at) else None,
            }
        )

    return {
        "consent_template": {
            "version": KVKK_CONSENT_VERSION,
            "text": KVKK_INDIVIDUAL_CONSENT_TEXT if is_ind else KVKK_DEFAULT_CONSENT_TEXT,
        },
        "children": children,
    }


def grant_parent_consent(
    db: Session,
    parent: User,
    student_id: str,
    consent_version: str = KVKK_CONSENT_VERSION,
    consent_text: str = KVKK_DEFAULT_CONSENT_TEXT,
    ip_address: Optional[str] = None,
) -> Dict[str, Any]:
    repo = ScopedRepository(db=db, actor=parent)
    student = repo.get_accessible_student_or_404(student_id)
    is_ind = repo.is_individual

    now = utcnow()
    if is_ind:
        consent = db.execute(
            select(Consent).where(
                Consent.institution_id.is_(None),
                Consent.parent_id == parent.id,
                Consent.student_id == student.id,
            )
        ).scalar_one_or_none()
        default_text = KVKK_INDIVIDUAL_CONSENT_TEXT
    else:
        consent = db.execute(
            select(Consent).where(
                Consent.institution_id == repo.inst_id,
                Consent.parent_id == parent.id,
                Consent.student_id == student.id,
            )
        ).scalar_one_or_none()
        default_text = KVKK_DEFAULT_CONSENT_TEXT

    eff_text = (consent_text or default_text).strip()
    eff_ver = (consent_version or KVKK_CONSENT_VERSION).strip()

    if consent:
        consent.is_active = True
        consent.consent_version = eff_ver
        consent.consent_text = eff_text
        consent.ip_address = ip_address
        consent.accepted_at = now
        consent.revoked_at = None
    else:
        consent = Consent(
            institution_id=None if is_ind else repo.inst_id,
            parent_id=parent.id,
            student_id=student.id,
            consent_version=eff_ver,
            consent_text=eff_text,
            is_active=True,
            ip_address=ip_address,
            accepted_at=now,
            revoked_at=None,
        )
        db.add(consent)
        db.flush()

    record_audit_event(
        db=db,
        action="consent.grant",
        actor=parent,
        target_type="consent",
        target_id=consent.id,
        metadata={"version": eff_ver, "status": "active"},
        ip_address=ip_address,
    )
    db.commit()
    return {
        "consent_id": consent.id,
        "student_id": student.id,
        "is_active": True,
        "consent_version": consent.consent_version,
        "accepted_at": consent.accepted_at.isoformat() if consent.accepted_at else None,
    }


def revoke_parent_consent(
    db: Session,
    parent: User,
    student_id: str,
    ip_address: Optional[str] = None,
) -> Dict[str, Any]:
    repo = ScopedRepository(db=db, actor=parent)
    student = repo.get_accessible_student_or_404(student_id)
    is_ind = repo.is_individual

    if is_ind:
        consent = db.execute(
            select(Consent).where(
                Consent.institution_id.is_(None),
                Consent.parent_id == parent.id,
                Consent.student_id == student.id,
            )
        ).scalar_one_or_none()
        default_text = KVKK_INDIVIDUAL_CONSENT_TEXT
    else:
        consent = db.execute(
            select(Consent).where(
                Consent.institution_id == repo.inst_id,
                Consent.parent_id == parent.id,
                Consent.student_id == student.id,
            )
        ).scalar_one_or_none()
        default_text = KVKK_DEFAULT_CONSENT_TEXT

    now = utcnow()
    if consent:
        consent.is_active = False
        consent.revoked_at = now
        consent.ip_address = ip_address
    else:
        consent = Consent(
            institution_id=None if is_ind else repo.inst_id,
            parent_id=parent.id,
            student_id=student.id,
            consent_version=KVKK_CONSENT_VERSION,
            consent_text=default_text,
            is_active=False,
            ip_address=ip_address,
            accepted_at=None,
            revoked_at=now,
        )
        db.add(consent)
        db.flush()

    record_audit_event(
        db=db,
        action="consent.revoke",
        actor=parent,
        target_type="consent",
        target_id=consent.id,
        metadata={"status": "revoked"},
        ip_address=ip_address,
    )
    db.commit()
    return {
        "consent_id": consent.id,
        "student_id": student.id,
        "is_active": False,
        "revoked_at": consent.revoked_at.isoformat() if consent.revoked_at else None,
    }


# ------------------------------------------------------------------
# Medya Yükleme ve Güvenli Akış (Stream)
# ------------------------------------------------------------------

def ensure_active_consent_for_student(db: Session, institution_id: Optional[str], student_id: str) -> None:
    if institution_id is None:
        active = db.execute(
            select(Consent.id).where(
                Consent.institution_id.is_(None),
                Consent.student_id == student_id,
                Consent.is_active.is_(True),
            )
        ).first()
    else:
        active = db.execute(
            select(Consent.id).where(
                Consent.institution_id == institution_id,
                Consent.student_id == student_id,
                Consent.is_active.is_(True),
            )
        ).first()
    if not active:
        raise HTTPException(
            status_code=403,
            detail="KVKK gereği veli açık rızası bulunmayan veya rızası geri çekilmiş öğrenci için medya yüklenemez ve görüntülenemez.",
        )


async def upload_project_media(
    db: Session,
    actor: User,
    project_id: str,
    upload_file: UploadFile,
    caption: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> Dict[str, Any]:
    is_ind = _is_individual_user(actor)
    if is_ind:
        if actor.role not in ("student", "parent"):
            raise HTTPException(status_code=403, detail="Medya yükleme yetkiniz bulunmuyor.")
    else:
        if actor.role not in ("teacher", "school_admin", "school_staff"):
            raise HTTPException(status_code=403, detail="Medya yükleme yetkiniz bulunmuyor.")

    repo = ScopedRepository(db=db, actor=actor)
    proj: Project = repo.get_project_row_or_404(project_id)

    # 1. Veli açık rıza kontrolü (rıza yoksa 403!)
    eff_inst_id = None if is_ind else repo.inst_id
    ensure_active_consent_for_student(db, eff_inst_id, proj.owner_student_id)

    # 2. Dosya içeriğini oku ve boyut / magic-byte MIME kontrolü yap
    raw_bytes = await upload_file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Boş medya dosyası yüklenemez.")

    detected_mime = detect_mime_from_magic_bytes(raw_bytes)
    if not detected_mime or detected_mime not in ALLOWED_MIME_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Desteklenmeyen medya formatı. Yalnızca gerçek JPG, PNG, MP4 veya WebM dosyaları yüklenebilir.",
        )

    is_image = detected_mime.startswith("image/")
    max_allowed = MAX_IMAGE_BYTES if is_image else MAX_VIDEO_BYTES
    if len(raw_bytes) > max_allowed:
        limit_mb = max_allowed // (1024 * 1024)
        raise HTTPException(status_code=413, detail=f"Dosya boyutu çok büyük (üst limit: {limit_mb} MB).")

    # 3. Görsellerde EXIF/GPS verisini tamamen temizle
    final_bytes = strip_image_exif_and_reencode(raw_bytes, detected_mime) if is_image else raw_bytes

    # 4. Web kökü dışında rastgele UUID dosya adıyla sakla
    ext = ALLOWED_MIME_EXTENSIONS[detected_mime]
    random_name = f"{uuid.uuid4().hex}{ext}"
    if is_ind:
        target_folder = os.path.join(get_media_storage_dir(), "individual", proj.owner_student_id)
        storage_key = f"individual/{proj.owner_student_id}/{random_name}"
    else:
        target_folder = os.path.join(get_media_storage_dir(), repo.inst_id)
        storage_key = f"{repo.inst_id}/{random_name}"
    os.makedirs(target_folder, exist_ok=True)
    abs_target = os.path.join(target_folder, random_name)

    with open(abs_target, "wb") as f:
        f.write(final_bytes)

    safe_orig = os.path.basename(upload_file.filename or f"proje_medya{ext}")[:120]
    media_row = Media(
        institution_id=eff_inst_id,
        project_id=proj.id,
        student_id=proj.owner_student_id,
        uploaded_by=actor.id,
        storage_key=storage_key,
        original_filename=safe_orig,
        mime_type=detected_mime,
        size_bytes=len(final_bytes),
        caption=(caption or "").strip()[:240] or None,
        is_deleted=False,
    )
    db.add(media_row)
    db.flush()

    # 5. Uygulama içi bildirim oluştur
    owner = db.get(User, proj.owner_student_id)
    owner_name = owner.display_name if owner else "Öğrenciniz"
    media_kind_tr = "fotoğrafı" if is_image else "videosu"

    if is_ind:
        if actor.role == "student":
            parent_links = db.execute(
                select(ParentStudent).where(
                    ParentStudent.institution_id.is_(None),
                    ParentStudent.student_id == proj.owner_student_id,
                )
            ).scalars().all()
            for pl in parent_links:
                db.add(
                    Notification(
                        institution_id=None,
                        recipient_user_id=pl.parent_id,
                        title=f"📸 Yeni Proje {media_kind_tr.capitalize()} Eklendi!",
                        message=f"{owner_name}, '{proj.title}' projesine yeni bir devre {media_kind_tr} yükledi!",
                        notification_type="media_uploaded",
                        related_project_id=proj.id,
                        related_media_id=media_row.id,
                    )
                )
        elif actor.role == "parent":
            db.add(
                Notification(
                    institution_id=None,
                    recipient_user_id=proj.owner_student_id,
                    title=f"📸 Velin Proje {media_kind_tr.capitalize()} Ekledi!",
                    message=f"{actor.display_name}, '{proj.title}' projene yeni bir {media_kind_tr} ekledi!",
                    notification_type="media_uploaded",
                    related_project_id=proj.id,
                    related_media_id=media_row.id,
                )
            )
    else:
        parent_links = db.execute(
            select(ParentStudent).where(
                ParentStudent.institution_id == repo.inst_id,
                ParentStudent.student_id == proj.owner_student_id,
            )
        ).scalars().all()
        for pl in parent_links:
            db.add(
                Notification(
                    institution_id=repo.inst_id,
                    recipient_user_id=pl.parent_id,
                    title=f"📸 Yeni Proje {media_kind_tr.capitalize()} Eklendi!",
                    message=f"{owner_name} adlı öğrencinin '{proj.title}' projesine öğretmeni tarafından yeni {media_kind_tr} yüklendi.",
                    notification_type="media_uploaded",
                    related_project_id=proj.id,
                    related_media_id=media_row.id,
                )
            )

    record_audit_event(
        db=db,
        action="media.upload",
        actor=actor,
        target_type="media",
        target_id=media_row.id,
        metadata={"mime_type": detected_mime, "status": "uploaded"},
        ip_address=ip_address,
    )
    db.commit()

    return {
        "id": media_row.id,
        "project_id": proj.id,
        "student_id": proj.owner_student_id,
        "mime_type": media_row.mime_type,
        "size_bytes": media_row.size_bytes,
        "caption": media_row.caption,
        "stream_url": f"/api/media/{media_row.id}/stream",
        "created_at": media_row.created_at.isoformat() if media_row.created_at else "",
    }


def _verify_media_viewer_scope(db: Session, actor: User, media_row: Media) -> None:
    """
    Medya görüntüleme yetkisi:
    - Kurumsal: YALNIZ atanmış teacher, school_admin, school_staff, eşleşmiş parent (super_admin & kurumsal student -> 403).
    - Bireysel: YALNIZ projenin sahibi bireysel student veya eşleşmiş bireysel parent (super_admin -> 403).
    - Sınır dışı / eşleşmemiş / başka kurum -> 404.
    - Veli KVKK rızası geri çekilmişse -> anında 403!
    """
    if actor.role == "super_admin":
        raise HTTPException(status_code=403, detail="Bu medya içeriğini görüntüleme yetkiniz bulunmuyor.")

    is_ind = _is_individual_user(actor)
    if not is_ind and actor.role == "student":
        raise HTTPException(status_code=403, detail="Bu medya içeriğini görüntüleme yetkiniz bulunmuyor.")

    repo = ScopedRepository(db=db, actor=actor)
    if is_ind:
        if media_row.institution_id is not None or media_row.is_deleted:
            raise HTTPException(status_code=404, detail="Medya bulunamadı.")
    else:
        if media_row.institution_id != repo.inst_id or media_row.is_deleted:
            raise HTTPException(status_code=404, detail="Medya bulunamadı.")

    # Öğrenciye erişim kapsamını doğrula (atanmamış sınıf veya eşleşmemiş veli ise 404 fırlatır!)
    repo.get_accessible_student_or_404(media_row.student_id)

    # Veli rızası hala aktif mi kontrol et (geri çekildiyse anında 403!)
    ensure_active_consent_for_student(db, None if is_ind else repo.inst_id, media_row.student_id)


def list_project_media_for_actor(db: Session, actor: User, project_id: str) -> List[Dict[str, Any]]:
    if actor.role == "super_admin":
        raise HTTPException(status_code=403, detail="Proje medyalarını görüntüleme yetkiniz bulunmuyor.")

    is_ind = _is_individual_user(actor)
    if not is_ind and actor.role == "student":
        raise HTTPException(status_code=403, detail="Proje medyalarını görüntüleme yetkiniz bulunmuyor.")

    repo = ScopedRepository(db=db, actor=actor)
    proj = repo.get_project_row_or_404(project_id)

    # Veli rızası geri çekilmişse mevcut medya listesi kapalıdır
    if not repo.has_active_parent_consent(proj.owner_student_id):
        return []

    if is_ind:
        rows = db.execute(
            select(Media)
            .where(
                Media.institution_id.is_(None),
                Media.project_id == proj.id,
                Media.is_deleted.is_(False),
            )
            .order_by(desc(Media.created_at))
        ).scalars().all()
    else:
        rows = db.execute(
            select(Media)
            .where(
                Media.institution_id == repo.inst_id,
                Media.project_id == proj.id,
                Media.is_deleted.is_(False),
            )
            .order_by(desc(Media.created_at))
        ).scalars().all()

    return [
        {
            "id": m.id,
            "project_id": m.project_id,
            "student_id": m.student_id,
            "mime_type": m.mime_type,
            "size_bytes": m.size_bytes,
            "caption": m.caption,
            "stream_url": f"/api/media/{m.id}/stream",
            "created_at": m.created_at.isoformat() if m.created_at else "",
        }
        for m in rows
    ]


def resolve_authorized_media_file(db: Session, actor: User, media_id: str) -> Tuple[str, Media]:
    media_row = db.get(Media, media_id)
    if not media_row:
        if actor.role == "super_admin" or (actor.role == "student" and not _is_individual_user(actor)):
            raise HTTPException(status_code=403, detail="Bu medya içeriğini görüntüleme yetkiniz bulunmuyor.")
        raise HTTPException(status_code=404, detail="Medya bulunamadı.")

    _verify_media_viewer_scope(db, actor, media_row)

    base_dir = os.path.abspath(get_media_storage_dir())
    rel_parts = media_row.storage_key.split("/")
    full_path = os.path.abspath(os.path.join(base_dir, *rel_parts))
    # Path traversal koruması
    if not full_path.startswith(base_dir + os.sep) or not os.path.isfile(full_path):
        raise HTTPException(status_code=404, detail="Medya dosyası bulunamadı.")

    return full_path, media_row


# ------------------------------------------------------------------
# Uygulama İçi Bildirimler
# ------------------------------------------------------------------

def list_user_notifications(db: Session, actor: User) -> Dict[str, Any]:
    if actor.role == "super_admin":
        return {"unread_count": 0, "items": []}

    is_ind = _is_individual_user(actor)
    if not is_ind and not actor.institution_id:
        return {"unread_count": 0, "items": []}

    inst_filter = (
        Notification.institution_id.is_(None)
        if is_ind
        else (Notification.institution_id == actor.institution_id)
    )

    rows = db.execute(
        select(Notification)
        .where(
            inst_filter,
            Notification.recipient_user_id == actor.id,
        )
        .order_by(desc(Notification.created_at))
        .limit(50)
    ).scalars().all()

    unread = db.execute(
        select(func.count(Notification.id)).where(
            inst_filter,
            Notification.recipient_user_id == actor.id,
            Notification.is_read.is_(False),
        )
    ).scalar() or 0

    return {
        "unread_count": int(unread),
        "items": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "notification_type": n.notification_type,
                "related_project_id": n.related_project_id,
                "related_media_id": n.related_media_id,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else "",
            }
            for n in rows
        ],
    }


def mark_notification_read(db: Session, actor: User, notification_id: str) -> Dict[str, Any]:
    if actor.role == "super_admin":
        raise HTTPException(status_code=404, detail="Bildirim bulunamadı.")
    is_ind = _is_individual_user(actor)
    if not is_ind and not actor.institution_id:
        raise HTTPException(status_code=404, detail="Bildirim bulunamadı.")

    inst_filter = (
        Notification.institution_id.is_(None)
        if is_ind
        else (Notification.institution_id == actor.institution_id)
    )
    notif = db.execute(
        select(Notification).where(
            Notification.id == notification_id,
            inst_filter,
            Notification.recipient_user_id == actor.id,
        )
    ).scalar_one_or_none()
    if not notif:
        raise HTTPException(status_code=404, detail="Bildirim bulunamadı.")
    notif.is_read = True
    db.commit()
    return {"id": notif.id, "is_read": True}
