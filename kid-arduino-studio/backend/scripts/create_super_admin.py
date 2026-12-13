"""
CLI aracı: İlk super_admin hesabını güvenli şekilde oluşturur (kod içinde sabit parola yoktur).

Kullanım:
  python -m scripts.create_super_admin --username superadmin --email admin@kidarduino.local
"""

import argparse
import getpass
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import or_, select

from app.auth.security import hash_secret
from app.db.models import User
from app.db.session import get_session_local, init_db, reset_db_engine
from app.services.audit_service import record_audit_event


def create_super_admin_user(
    username: str,
    password: str,
    email: str | None = None,
    display_name: str = "Sistem Yöneticisi",
    database_url: str | None = None,
) -> User:
    if database_url:
        reset_db_engine(database_url)
    init_db()

    if len(password) < 8:
        raise ValueError("Parola en az 8 karakter uzunluğunda olmalıdır.")

    clean_username = username.strip()
    clean_email = email.strip() if email and email.strip() else None

    session_factory = get_session_local()
    with session_factory() as db:
        conditions = [User.username == clean_username]
        if clean_email:
            conditions.append(User.email == clean_email)
        existing = db.execute(select(User).where(or_(*conditions))).scalar_one_or_none()
        if existing:
            raise ValueError(f"'{clean_username}' veya e-posta adresi zaten kayıtlı.")

        user = User(
            institution_id=None,
            role="super_admin",
            username=clean_username,
            email=clean_email,
            display_name=display_name,
            avatar="🛡️",
            password_hash=hash_secret(password),
            is_active=True,
        )
        db.add(user)
        db.flush()
        record_audit_event(
            db=db,
            action="super_admin.cli_create",
            actor=user,
            target_type="user",
            target_id=user.id,
            metadata={"status": "created"},
        )
        db.commit()
        return user


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a super_admin user for Kid Arduino Studio.")
    parser.add_argument("--username", required=True, help="Super admin username")
    parser.add_argument("--email", default=None, help="Super admin email (optional)")
    parser.add_argument("--password", default=None, help="Super admin password (prompted securely if omitted)")
    parser.add_argument("--display-name", default="Sistem Yöneticisi", help="Display name")
    parser.add_argument("--database-url", default=None, help="Optional DATABASE_URL override")
    args = parser.parse_args()

    password = args.password or getpass.getpass("Super Admin Parolası (en az 8 karakter): ")
    user = create_super_admin_user(
        username=args.username,
        password=password,
        email=args.email,
        display_name=args.display_name,
        database_url=args.database_url,
    )
    print(f"[Başarılı] super_admin oluşturuldu: id={user.id}, username={user.username}")


if __name__ == "__main__":
    main()
