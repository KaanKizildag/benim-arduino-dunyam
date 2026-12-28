"""
Authentication & session management service for adults (username/email + Argon2 password)
and students (class join_code + avatar/name + Argon2 4-6 digit PIN with child-friendly lockout).
"""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import os
import re
import time
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.auth.security import (
    create_jwt_token,
    generate_csrf_token,
    generate_random_pin,
    hash_secret,
    validate_pin_format,
    verify_secret,
)
from app.db.models import Classroom, ClassStudent, Consent, Institution, ParentStudent, User, UserSession, utcnow
from app.services.audit_service import record_audit_event

USERNAME_REGEX = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{2,31}$")
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

ADULT_ROLES = ("super_admin", "school_admin", "school_staff", "teacher", "parent")
ADULT_MAX_FAILED_ATTEMPTS = 5
ADULT_LOCKOUT_SECONDS = 300

STUDENT_MAX_FAILED_ATTEMPTS = 3
STUDENT_BASE_LOCKOUT_SECONDS = 30

# IP bazlı hafif bellek içi rate-limit (bilinmeyen kullanıcı/sınıf kodu taramasını önler)
_IP_ATTEMPTS: Dict[str, List[float]] = defaultdict(list)
IP_WINDOW_SECONDS = 60.0
IP_MAX_REQUESTS_PER_WINDOW = 25


def clear_rate_limit_cache() -> None:
    _IP_ATTEMPTS.clear()


def check_ip_rate_limit(ip_address: Optional[str], bucket: str = "login") -> None:
    key = f"{bucket}:{ip_address or 'local'}"
    now = time.time()
    recent = [ts for ts in _IP_ATTEMPTS[key] if now - ts < IP_WINDOW_SECONDS]
    if len(recent) >= IP_MAX_REQUESTS_PER_WINDOW:
        raise HTTPException(
            status_code=429,
            detail="Çok fazla giriş denemesi yapıldı. Lütfen 1 dakika bekleyip tekrar deneyin.",
        )
    recent.append(now)
    _IP_ATTEMPTS[key] = recent


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def build_user_profile_dict(db: Session, user: User) -> Dict[str, Any]:
    inst_name = None
    inst_status = None
    if user.institution_id:
        inst = db.get(Institution, user.institution_id)
        if inst:
            inst_name = inst.name
            inst_status = inst.status

    classes_info: List[Dict[str, Any]] = []
    if user.role == "student" and user.institution_id:
        rows = db.execute(
            select(Classroom)
            .join(ClassStudent, ClassStudent.class_id == Classroom.id)
            .where(
                ClassStudent.institution_id == user.institution_id,
                ClassStudent.student_id == user.id,
            )
        ).scalars().all()
        classes_info = [{"id": c.id, "name": c.name, "join_code": c.join_code} for c in rows]

    linked_parents_count = 0
    has_active_consent = False
    if user.role == "student" and user.account_type == "individual" and user.institution_id is None:
        linked_parents_count = int(
            db.execute(
                select(func.count(ParentStudent.id)).where(
                    ParentStudent.institution_id.is_(None),
                    ParentStudent.student_id == user.id,
                )
            ).scalar()
            or 0
        )
        has_active_consent = bool(
            db.execute(
                select(Consent.id).where(
                    Consent.institution_id.is_(None),
                    Consent.student_id == user.id,
                    Consent.is_active.is_(True),
                )
            ).first()
        )

    return {
        "id": user.id,
        "role": user.role,
        "account_type": user.account_type or "institutional",
        "username": user.username,
        "email": user.email if user.role != "student" else None,
        "display_name": user.display_name,
        "avatar": user.avatar,
        "institution_id": user.institution_id,
        "institution_name": inst_name,
        "institution_status": inst_status,
        "classes": classes_info,
        "linked_parents_count": linked_parents_count,
        "has_active_consent": has_active_consent,
    }


def create_user_session(
    db: Session,
    user: User,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> tuple[str, str, UserSession]:
    csrf_token = generate_csrf_token()
    sess = UserSession(
        user_id=user.id,
        institution_id=user.institution_id,
        csrf_token=csrf_token,
        ip_address=ip_address,
        user_agent=(user_agent or "")[:250] or None,
        expires_at=utcnow() + timedelta(hours=12),
    )
    db.add(sess)
    db.flush()
    jwt_token, expires_at = create_jwt_token(
        user_id=user.id,
        session_id=sess.id,
        role=user.role,
        institution_id=user.institution_id,
    )
    sess.expires_at = expires_at
    db.flush()
    return jwt_token, csrf_token, sess


def authenticate_adult(
    db: Session,
    identifier: str,
    password: str,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> tuple[User, str, str]:
    check_ip_rate_limit(ip_address, "adult_login")
    clean_id = (identifier or "").strip().lower()
    if not clean_id or not password:
        raise HTTPException(status_code=400, detail="Lütfen kullanıcı adı/e-posta ve parolanızı girin.")

    user = db.execute(
        select(User).where(
            User.role.in_(ADULT_ROLES),
            or_(
                func.lower(User.username) == clean_id,
                func.lower(User.email) == clean_id,
            ),
        )
    ).scalar_one_or_none()

    # Sistemde henüz hiç super_admin yoksa .env içindeki INITIAL_SUPER_ADMIN_* bilgilerini anında uygula
    if not user:
        has_super_admin = db.execute(select(User.id).where(User.role == "super_admin")).first()
        if not has_super_admin:
            bootstrapped = bootstrap_super_admin_from_env(db)
            if bootstrapped:
                user = db.execute(
                    select(User).where(
                        User.role.in_(ADULT_ROLES),
                        or_(
                            func.lower(User.username) == clean_id,
                            func.lower(User.email) == clean_id,
                        ),
                    )
                ).scalar_one_or_none()

    now = utcnow()
    if user:
        locked_until = _as_utc(user.locked_until)
        if locked_until and locked_until > now:
            remaining = max(1, int((locked_until - now).total_seconds()))
            raise HTTPException(
                status_code=429,
                detail=f"Çok fazla hatalı parola denemesi yapıldı. Lütfen {remaining} saniye sonra tekrar deneyin.",
            )

    if not user or not verify_secret(password, user.password_hash):
        if user:
            user.failed_login_count = (user.failed_login_count or 0) + 1
            if user.failed_login_count >= ADULT_MAX_FAILED_ATTEMPTS:
                user.locked_until = now + timedelta(seconds=ADULT_LOCKOUT_SECONDS)
                record_audit_event(
                    db=db,
                    action="auth.adult_lockout",
                    actor=user,
                    target_type="user",
                    target_id=user.id,
                    metadata={"status": "locked"},
                    ip_address=ip_address,
                )
                db.commit()
                raise HTTPException(
                    status_code=429,
                    detail="Çok fazla hatalı parola denemesi nedeniyle hesabınız geçici olarak kilitlendi. Lütfen 5 dakika bekleyin.",
                )
            db.commit()
        raise HTTPException(status_code=401, detail="Kullanıcı adı/e-posta veya parola hatalı.")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Bu kullanıcı hesabı devre dışı bırakılmış.")

    if user.institution_id:
        inst = db.get(Institution, user.institution_id)
        if not inst or inst.status != "active":
            raise HTTPException(status_code=403, detail="Bağlı olduğunuz kurum şu anda askıya alınmış durumda.")

    user.failed_login_count = 0
    user.locked_until = None
    jwt_token, csrf_token, _ = create_user_session(db, user, ip_address=ip_address, user_agent=user_agent)
    record_audit_event(
        db=db,
        action="auth.login",
        actor=user,
        target_type="user",
        target_id=user.id,
        metadata={"role": user.role, "status": "success"},
        ip_address=ip_address,
    )
    db.commit()
    return user, jwt_token, csrf_token


def get_class_roster_by_join_code(
    db: Session,
    join_code: str,
    ip_address: Optional[str] = None,
) -> Dict[str, Any]:
    check_ip_rate_limit(ip_address, "class_roster")
    code = (join_code or "").strip().upper()
    if not code:
        raise HTTPException(status_code=400, detail="Lütfen öğretmeninin verdiği sınıf kodunu yaz! 🏫")

    classroom = db.execute(
        select(Classroom).where(Classroom.join_code == code, Classroom.is_active.is_(True))
    ).scalar_one_or_none()
    if not classroom:
        raise HTTPException(
            status_code=404,
            detail="Bu sınıf kodunu bulamadık 🤔 Kodunu kontrol edip tekrar dener misin?",
        )

    inst = db.get(Institution, classroom.institution_id)
    if not inst or inst.status != "active":
        raise HTTPException(
            status_code=403,
            detail="Okul hesabınız şu anda bakımda görünüyor. Lütfen öğretmeninize danışın.",
        )

    students = db.execute(
        select(User)
        .join(ClassStudent, ClassStudent.student_id == User.id)
        .where(
            ClassStudent.institution_id == classroom.institution_id,
            ClassStudent.class_id == classroom.id,
            User.role == "student",
            User.is_active.is_(True),
        )
        .order_by(User.display_name.asc())
    ).scalars().all()

    return {
        "class_id": classroom.id,
        "class_name": classroom.name,
        "institution_name": inst.name,
        "students": [
            {
                "id": s.id,
                "display_name": s.display_name,
                "avatar": s.avatar,
            }
            for s in students
        ],
    }


def authenticate_student_pin(
    db: Session,
    join_code: str,
    pin: str,
    student_id: Optional[str] = None,
    display_name: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> tuple[User, str, str]:
    check_ip_rate_limit(ip_address, "student_login")
    code = (join_code or "").strip().upper()
    clean_pin = (pin or "").strip()

    if not code:
        raise HTTPException(status_code=400, detail="Lütfen önce sınıf giriş kodunu yaz! 🏫")
    if not validate_pin_format(clean_pin):
        raise HTTPException(status_code=400, detail="PIN kodun 4 ile 6 haneli rakamlardan oluşmalı! 🔢")

    classroom = db.execute(
        select(Classroom).where(Classroom.join_code == code, Classroom.is_active.is_(True))
    ).scalar_one_or_none()
    if not classroom:
        raise HTTPException(
            status_code=404,
            detail="Sınıf kodu bulunamadı 🤔 Öğretmeninden sınıf kodunu tekrar kontrol edebilirsin!",
        )

    inst = db.get(Institution, classroom.institution_id)
    if not inst or inst.status != "active":
        raise HTTPException(
            status_code=403,
            detail="Okul stüdyosu şu anda kapalı görünüyor. Öğretmenine haber verebilirsin!",
        )

    stmt = (
        select(User)
        .join(ClassStudent, ClassStudent.student_id == User.id)
        .where(
            ClassStudent.institution_id == classroom.institution_id,
            ClassStudent.class_id == classroom.id,
            User.role == "student",
            User.is_active.is_(True),
        )
    )
    if student_id:
        stmt = stmt.where(User.id == student_id)
    elif display_name:
        stmt = stmt.where(func.lower(User.display_name) == display_name.strip().lower())
    else:
        raise HTTPException(status_code=400, detail="Lütfen listeden kendi ismini ve avatarını seç! 🧑‍🚀")

    student = db.execute(stmt).scalar_one_or_none()
    if not student:
        raise HTTPException(status_code=404, detail="Seçtiğin öğrenci bu sınıfta bulunamadı 🤔")

    now = utcnow()
    locked_until = _as_utc(student.locked_until)
    if locked_until and locked_until > now:
        wait_secs = max(1, int((locked_until - now).total_seconds()))
        raise HTTPException(
            status_code=429,
            detail=(
                f"⏳ PIN kodun birkaç kez üst üste karışmış görünüyor! "
                f"Güvenliğin için lütfen {wait_secs} saniye bekleyip tekrar dene ya da öğretmeninden yeni PIN iste 😊"
            ),
        )

    if not verify_secret(clean_pin, student.pin_hash):
        student.failed_login_count = (student.failed_login_count or 0) + 1
        if student.failed_login_count >= STUDENT_MAX_FAILED_ATTEMPTS:
            multiplier = student.failed_login_count - STUDENT_MAX_FAILED_ATTEMPTS + 1
            lock_secs = min(180, STUDENT_BASE_LOCKOUT_SECONDS * multiplier)
            student.locked_until = now + timedelta(seconds=lock_secs)
            record_audit_event(
                db=db,
                action="auth.student_pin_cooldown",
                actor=student,
                target_type="user",
                target_id=student.id,
                metadata={"status": "cooldown"},
                ip_address=ip_address,
            )
            db.commit()
            raise HTTPException(
                status_code=429,
                detail=(
                    f"⏳ PIN kodun birkaç kez yanlış girildi! Merak etme, güvenliğin için "
                    f"{lock_secs} saniye dinlenip tekrar deneyebilirsin. Unuttuysan öğretmenin tek tıkla yenileyebilir! 😊"
                ),
            )
        db.commit()
        raise HTTPException(
            status_code=401,
            detail="🔑 PIN kodun doğru görünmüyor, rakamları kontrol edip tekrar dener misin?",
        )

    student.failed_login_count = 0
    student.locked_until = None
    jwt_token, csrf_token, _ = create_user_session(db, student, ip_address=ip_address, user_agent=user_agent)
    record_audit_event(
        db=db,
        action="auth.student_login",
        actor=student,
        target_type="user",
        target_id=student.id,
        metadata={"role": "student", "status": "success"},
        ip_address=ip_address,
    )
    db.commit()
    return student, jwt_token, csrf_token


def validate_individual_username(raw_username: str) -> str:
    clean = (raw_username or "").strip().lower()
    if not clean or not USERNAME_REGEX.match(clean):
        raise HTTPException(
            status_code=400,
            detail="Kullanıcı adı 3-32 karakter olmalı; yalnızca İngilizce harf, rakam, nokta, alt çizgi (_) veya tire (-) içermelidir.",
        )
    return clean


def register_individual_parent(
    db: Session,
    display_name: str,
    email: str,
    password: str,
    username: Optional[str] = None,
    avatar: str = "👪",
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> tuple[User, str, str]:
    check_ip_rate_limit(ip_address, "register_parent")
    clean_name = (display_name or "").strip()
    clean_email = (email or "").strip().lower()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Lütfen ad soyad bilgisini girin.")
    if not clean_email or not EMAIL_REGEX.match(clean_email):
        raise HTTPException(status_code=400, detail="Lütfen geçerli bir e-posta adresi girin.")
    if not password or len(password) < 8:
        raise HTTPException(status_code=400, detail="Parola en az 8 karakter olmalıdır.")

    clean_uname: Optional[str] = None
    if username and username.strip():
        clean_uname = validate_individual_username(username)
        if db.execute(select(User.id).where(func.lower(User.username) == clean_uname)).first():
            raise HTTPException(status_code=409, detail="Bu kullanıcı adı zaten kullanımda.")

    if db.execute(select(User.id).where(func.lower(User.email) == clean_email)).first():
        raise HTTPException(status_code=409, detail="Bu e-posta adresi zaten kayıtlı.")

    parent = User(
        institution_id=None,
        account_type="individual",
        role="parent",
        username=clean_uname,
        email=clean_email,
        display_name=clean_name,
        avatar=(avatar or "👪").strip()[:16] or "👪",
        password_hash=hash_secret(password),
        is_active=True,
    )
    db.add(parent)
    db.flush()

    jwt_token, csrf_token, _ = create_user_session(db, parent, ip_address=ip_address, user_agent=user_agent)
    record_audit_event(
        db=db,
        action="auth.register_individual_parent",
        actor=parent,
        target_type="user",
        target_id=parent.id,
        metadata={"role": "parent", "status": "created"},
        ip_address=ip_address,
    )
    db.commit()
    return parent, jwt_token, csrf_token


def register_individual_student(
    db: Session,
    display_name: str,
    username: str,
    pin: str,
    avatar: str = "🧑‍🚀",
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> tuple[User, str, str]:
    check_ip_rate_limit(ip_address, "register_student")
    clean_name = (display_name or "").strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Lütfen adını veya takma adını yaz! 🧑‍🚀")

    clean_uname = validate_individual_username(username)
    clean_pin = (pin or "").strip()
    if not validate_pin_format(clean_pin):
        raise HTTPException(status_code=400, detail="PIN kodun 4 ile 6 haneli rakamlardan oluşmalı! 🔢")

    if db.execute(select(User.id).where(func.lower(User.username) == clean_uname)).first():
        raise HTTPException(
            status_code=409,
            detail="Bu mucit kullanıcı adı alınmış 🤔 Sonuna sevdiğin bir sayı ekleyip tekrar dener misin?",
        )

    student = User(
        institution_id=None,
        account_type="individual",
        role="student",
        username=clean_uname,
        email=None,  # KVKK veri minimizasyonu: öğrencilerden asla e-posta alınmaz
        display_name=clean_name,
        avatar=(avatar or "🧑‍🚀").strip()[:16] or "🧑‍🚀",
        pin_hash=hash_secret(clean_pin),
        is_active=True,
    )
    db.add(student)
    db.flush()

    jwt_token, csrf_token, _ = create_user_session(db, student, ip_address=ip_address, user_agent=user_agent)
    record_audit_event(
        db=db,
        action="auth.register_individual_student",
        actor=student,
        target_type="user",
        target_id=student.id,
        metadata={"role": "student", "status": "created"},
        ip_address=ip_address,
    )
    db.commit()
    return student, jwt_token, csrf_token


def authenticate_individual_student(
    db: Session,
    username: str,
    pin: str,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> tuple[User, str, str]:
    check_ip_rate_limit(ip_address, "student_individual_login")
    clean_uname = (username or "").strip().lower()
    clean_pin = (pin or "").strip()

    if not clean_uname:
        raise HTTPException(status_code=400, detail="Lütfen mucit kullanıcı adını yaz! 🧑‍🚀")
    if not validate_pin_format(clean_pin):
        raise HTTPException(status_code=400, detail="PIN kodun 4 ile 6 haneli rakamlardan oluşmalı! 🔢")

    student = db.execute(
        select(User).where(
            User.role == "student",
            User.account_type == "individual",
            User.institution_id.is_(None),
            func.lower(User.username) == clean_uname,
            User.is_active.is_(True),
        )
    ).scalar_one_or_none()

    if not student:
        raise HTTPException(
            status_code=401,
            detail="🔑 Kullanıcı adı veya PIN kodu eşleşmedi. Kontrol edip tekrar dener misin?",
        )

    now = utcnow()
    locked_until = _as_utc(student.locked_until)
    if locked_until and locked_until > now:
        wait_secs = max(1, int((locked_until - now).total_seconds()))
        raise HTTPException(
            status_code=429,
            detail=(
                f"⏳ PIN kodun birkaç kez üst üste karışmış görünüyor! "
                f"Güvenliğin için lütfen {wait_secs} saniye bekleyip tekrar dene ya da velinden yeni PIN iste 😊"
            ),
        )

    if not verify_secret(clean_pin, student.pin_hash):
        student.failed_login_count = (student.failed_login_count or 0) + 1
        if student.failed_login_count >= STUDENT_MAX_FAILED_ATTEMPTS:
            multiplier = student.failed_login_count - STUDENT_MAX_FAILED_ATTEMPTS + 1
            lock_secs = min(180, STUDENT_BASE_LOCKOUT_SECONDS * multiplier)
            student.locked_until = now + timedelta(seconds=lock_secs)
            record_audit_event(
                db=db,
                action="auth.student_pin_cooldown",
                actor=student,
                target_type="user",
                target_id=student.id,
                metadata={"status": "cooldown"},
                ip_address=ip_address,
            )
            db.commit()
            raise HTTPException(
                status_code=429,
                detail=(
                    f"⏳ PIN kodun birkaç kez yanlış girildi! Merak etme, güvenliğin için "
                    f"{lock_secs} saniye dinlenip tekrar deneyebilirsin. Unuttuysan velin panelinden tek tıkla PIN yenileyebilir! 😊"
                ),
            )
        db.commit()
        raise HTTPException(
            status_code=401,
            detail="🔑 Kullanıcı adı veya PIN kodu eşleşmedi. Kontrol edip tekrar dener misin?",
        )

    student.failed_login_count = 0
    student.locked_until = None
    jwt_token, csrf_token, _ = create_user_session(db, student, ip_address=ip_address, user_agent=user_agent)
    record_audit_event(
        db=db,
        action="auth.student_individual_login",
        actor=student,
        target_type="user",
        target_id=student.id,
        metadata={"role": "student", "status": "success"},
        ip_address=ip_address,
    )
    db.commit()
    return student, jwt_token, csrf_token


def revoke_session(db: Session, session_id: str, actor: Optional[User] = None, ip_address: Optional[str] = None) -> None:
    sess = db.get(UserSession, session_id)
    if sess and sess.revoked_at is None:
        sess.revoked_at = utcnow()
        if actor:
            record_audit_event(
                db=db,
                action="auth.logout",
                actor=actor,
                target_type="session",
                target_id=sess.id,
                metadata={"status": "revoked"},
                ip_address=ip_address,
            )
        db.commit()


def revoke_all_user_sessions(db: Session, user_id: str) -> None:
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def reset_student_pin_for_actor(
    db: Session,
    actor: User,
    student: User,
    explicit_pin: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> str:
    new_pin = explicit_pin.strip() if explicit_pin else generate_random_pin(4)
    if not validate_pin_format(new_pin):
        raise HTTPException(status_code=400, detail="Öğrenci PIN kodu 4 ile 6 haneli rakamlardan oluşmalıdır.")

    student.pin_hash = hash_secret(new_pin)
    student.failed_login_count = 0
    student.locked_until = None
    revoke_all_user_sessions(db, student.id)
    record_audit_event(
        db=db,
        action="student.pin_reset",
        actor=actor,
        target_type="user",
        target_id=student.id,
        metadata={"role": "student", "status": "reset"},
        ip_address=ip_address,
    )
    db.commit()
    return new_pin


def bootstrap_super_admin_from_env(db: Session) -> Optional[User]:
    """
    .env içerisinde INITIAL_SUPER_ADMIN_USERNAME ve INITIAL_SUPER_ADMIN_PASSWORD
    tanımlıysa ve sistemde henüz hiç super_admin yoksa ilk hesabı oluşturur.
    Kod içinde sabit parola tutulmaz.
    """
    from app.config import read_env_value

    existing = db.execute(select(User).where(User.role == "super_admin")).first()
    if existing:
        return existing[0]

    username = read_env_value("INITIAL_SUPER_ADMIN_USERNAME").strip().strip('"').strip("'")
    password = read_env_value("INITIAL_SUPER_ADMIN_PASSWORD").strip().strip('"').strip("'")
    email = read_env_value("INITIAL_SUPER_ADMIN_EMAIL").strip().strip('"').strip("'") or None

    if not username or not password:
        return None
    if len(password) < 8:
        print("[Bootstrap] INITIAL_SUPER_ADMIN_PASSWORD en az 8 karakter olmalıdır; atlandı.")
        return None

    conflict_conds = [func.lower(User.username) == username.lower()]
    if email:
        conflict_conds.append(func.lower(User.email) == email.lower())
    if db.execute(select(User.id).where(or_(*conflict_conds))).first():
        print(f"[Bootstrap] '{username}' kullanıcı adı veya e-posta adresi zaten başka bir hesapta kayıtlı; atlandı.")
        return None

    admin = User(
        institution_id=None,
        role="super_admin",
        username=username,
        email=email,
        display_name="Sistem Yöneticisi",
        avatar="🛡️",
        password_hash=hash_secret(password),
        is_active=True,
    )
    db.add(admin)
    db.flush()
    record_audit_event(
        db=db,
        action="super_admin.bootstrap",
        actor=admin,
        target_type="user",
        target_id=admin.id,
        metadata={"status": "created"},
    )
    db.commit()
    print(f"[Bootstrap] .env üzerinden super_admin oluşturuldu: username={admin.username}")
    return admin
