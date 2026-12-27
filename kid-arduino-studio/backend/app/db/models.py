"""
SQLAlchemy 2.x ORM models for Kid Arduino Studio RBAC, Multi-Tenancy, KVKK Consent, Media, Quotas, and Auditing.
"""

from datetime import datetime, timezone
import uuid
from typing import Optional, List
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return uuid.uuid4().hex


VALID_ROLES = (
    "super_admin",
    "school_admin",
    "school_staff",
    "teacher",
    "student",
    "parent",
)

ACCOUNT_TYPES = ("institutional", "individual")
PROJECT_STATUSES = ("draft", "submitted", "approved")
INSTITUTION_STATUSES = ("active", "suspended")


class Institution(Base):
    __tablename__ = "institutions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False, unique=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    daily_message_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    daily_project_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    student_daily_message_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    student_daily_project_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        CheckConstraint("status IN ('active', 'suspended')", name="ck_institutions_status"),
    )

    users: Mapped[List["User"]] = relationship("User", back_populates="institution")
    classes: Mapped[List["Classroom"]] = relationship("Classroom", back_populates="institution")


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    institution_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("institutions.id", ondelete="CASCADE"), nullable=True, index=True
    )
    account_type: Mapped[str] = mapped_column(String(24), nullable=False, default="institutional", index=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    username: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, unique=True, index=True)
    # Öğrenciler için kişisel veri minimizasyonu: e-posta ve telefon toplanmaz!
    email: Mapped[Optional[str]] = mapped_column(String(180), nullable=True, unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    avatar: Mapped[str] = mapped_column(String(32), nullable=False, default="🤖")
    password_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    pin_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    failed_login_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        CheckConstraint(
            "role IN ('super_admin', 'school_admin', 'school_staff', 'teacher', 'student', 'parent')",
            name="ck_users_role",
        ),
        CheckConstraint(
            "account_type IN ('institutional', 'individual')",
            name="ck_users_account_type",
        ),
        CheckConstraint(
            "(role = 'super_admin' AND institution_id IS NULL) "
            "OR (role IN ('school_admin', 'school_staff', 'teacher') AND institution_id IS NOT NULL AND account_type = 'institutional') "
            "OR (role IN ('student', 'parent') AND ("
            "(account_type = 'institutional' AND institution_id IS NOT NULL) "
            "OR (account_type = 'individual' AND institution_id IS NULL)"
            "))",
            name="ck_users_institution_required",
        ),
        CheckConstraint(
            "role != 'student' OR email IS NULL",
            name="ck_users_student_no_email",
        ),
    )

    institution: Mapped[Optional["Institution"]] = relationship("Institution", back_populates="users")


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    institution_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("institutions.id", ondelete="CASCADE"), nullable=True, index=True
    )
    csrf_token: Mapped[str] = mapped_column(String(128), nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Classroom(Base):
    __tablename__ = "classes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    institution_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("institutions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    grade_level: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    join_code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    institution: Mapped["Institution"] = relationship("Institution", back_populates="classes")


class ClassTeacher(Base):
    __tablename__ = "class_teachers"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    institution_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("institutions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    class_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    teacher_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        UniqueConstraint("class_id", "teacher_id", name="uq_class_teacher"),
    )


class ClassStudent(Base):
    __tablename__ = "class_students"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    institution_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("institutions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    class_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        UniqueConstraint("class_id", "student_id", name="uq_class_student"),
    )


class ParentStudent(Base):
    __tablename__ = "parent_students"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    institution_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("institutions.id", ondelete="CASCADE"), nullable=True, index=True
    )
    parent_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relation_label: Mapped[str] = mapped_column(String(48), nullable=False, default="Veli")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        UniqueConstraint("parent_id", "student_id", name="uq_parent_student"),
    )


class ParentPairingCode(Base):
    __tablename__ = "parent_pairing_codes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    student_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    used_by_parent_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Consent(Base):
    __tablename__ = "consents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    institution_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("institutions.id", ondelete="CASCADE"), nullable=True, index=True
    )
    parent_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    consent_version: Mapped[str] = mapped_column(String(32), nullable=False, default="kvkk-v1.0")
    consent_text: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        UniqueConstraint("parent_id", "student_id", name="uq_consent_parent_student"),
    )


class Inventory(Base):
    __tablename__ = "inventories"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    institution_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("institutions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    class_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("classes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    component_key: Mapped[str] = mapped_column(String(80), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_by: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        UniqueConstraint("class_id", "component_key", name="uq_inventory_class_component"),
    )


class UserInventory(Base):
    __tablename__ = "user_inventories"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    component_key: Mapped[str] = mapped_column(String(80), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_by: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        UniqueConstraint("user_id", "component_key", name="uq_user_inventory_user_component"),
    )


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    institution_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("institutions.id", ondelete="CASCADE"), nullable=True, index=True
    )
    owner_student_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    class_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("classes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    badge: Mapped[str] = mapped_column(String(80), nullable=False, default="AI Tasarımım ✨")
    difficulty: Mapped[str] = mapped_column(String(64), nullable=False, default="Özel Kurgu")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft", index=True)
    approved_by_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    teacher_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    parent_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    project_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at_label: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        CheckConstraint("status IN ('draft', 'submitted', 'approved')", name="ck_projects_status"),
        Index("ix_projects_inst_owner", "institution_id", "owner_student_id"),
    )


class Media(Base):
    __tablename__ = "media"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    institution_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("institutions.id", ondelete="CASCADE"), nullable=True, index=True
    )
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    uploaded_by: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    storage_key: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    original_filename: Mapped[str] = mapped_column(String(180), nullable=False, default="medya")
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    caption: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    institution_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("institutions.id", ondelete="CASCADE"), nullable=True, index=True
    )
    recipient_user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    notification_type: Mapped[str] = mapped_column(String(48), nullable=False, default="info")
    related_project_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    related_media_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class UsageCounter(Base):
    __tablename__ = "usage_counters"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    institution_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("institutions.id", ondelete="CASCADE"), nullable=True, index=True
    )
    tenant_key: Mapped[str] = mapped_column(String(64), nullable=False, default="individual", index=True)
    user_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    scope_key: Mapped[str] = mapped_column(String(96), nullable=False)
    usage_date: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    messages_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    projects_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tokens_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        UniqueConstraint("tenant_key", "scope_key", "usage_date", name="uq_usage_tenant_scope_date"),
    )


class AILog(Base):
    __tablename__ = "ai_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    institution_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("institutions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    user_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    timestamp: Mapped[str] = mapped_column(String(32), nullable=False)
    stage: Mapped[str] = mapped_column(String(120), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    provider: Mapped[str] = mapped_column(String(48), nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(48), nullable=False, default="SUCCESS")
    user_goal: Mapped[str] = mapped_column(Text, nullable=False, default="")
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    user_prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_response: Mapped[str] = mapped_column(Text, nullable=False, default="")
    processed_output_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    prompt_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_uuid)
    institution_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("institutions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_user_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False, default="system")
    action: Mapped[str] = mapped_column(String(96), nullable=False, index=True)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    target_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(96), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    updated_by: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
