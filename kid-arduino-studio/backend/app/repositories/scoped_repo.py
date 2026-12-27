"""
Centralized Multi-Tenant & Role-Scoped Repository Layer.

All institutional queries go through ScopedRepository so `institution_id`, class
assignment, student ownership, and parent links are enforced in one place.
Cross-institution or out-of-scope access always raises HTTP 404 to prevent
resource existence leakage.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.auth.security import generate_join_code, hash_secret, validate_pin_format
from app.db.models import (
    Classroom,
    ClassStudent,
    ClassTeacher,
    Consent,
    Institution,
    Inventory,
    Notification,
    ParentStudent,
    Project,
    User,
    UserInventory,
)
from app.db.session import get_db
from app.repositories.projects_repo import (
    delete_student_project,
    get_saved_projects_for_user,
    get_scoped_project_or_none,
    project_row_to_entry,
    save_student_project,
)
from app.services.audit_service import record_audit_event
from schemas import ProjeTasarimi, SavedProjectEntry


class ScopedRepository:
    """Actor-bound repository guaranteeing institution & role isolation."""

    def __init__(self, db: Session, actor: User):
        self.db = db
        self.actor = actor

    @property
    def is_individual(self) -> bool:
        return self.actor.account_type == "individual" and self.actor.institution_id is None

    @property
    def inst_id(self) -> str:
        if not self.actor.institution_id:
            raise HTTPException(status_code=403, detail="Bu işlem kuruma bağlı bir hesap gerektirir.")
        return self.actor.institution_id

    def ensure_not_super_admin_content_access(self) -> None:
        if self.actor.role == "super_admin":
            raise HTTPException(
                status_code=403,
                detail="Sistem yöneticisi (super_admin) öğrenci/veli kişisel verilerine ve proje içeriklerine erişemez.",
            )

    # ------------------------------------------------------------------
    # Sınıf ve Öğrenci Kapsam Yardımcıları
    # ------------------------------------------------------------------
    def get_teacher_assigned_class_ids(self) -> List[str]:
        rows = self.db.execute(
            select(ClassTeacher.class_id).where(
                ClassTeacher.institution_id == self.inst_id,
                ClassTeacher.teacher_id == self.actor.id,
            )
        ).scalars().all()
        return list(rows)

    def get_accessible_class_or_404(self, class_id: str) -> Classroom:
        self.ensure_not_super_admin_content_access()
        cls = self.db.execute(
            select(Classroom).where(
                Classroom.id == class_id,
                Classroom.institution_id == self.inst_id,
            )
        ).scalar_one_or_none()
        if not cls:
            raise HTTPException(status_code=404, detail="Sınıf bulunamadı.")

        if self.actor.role in ("school_admin", "school_staff"):
            return cls
        if self.actor.role == "teacher":
            assigned = self.db.execute(
                select(ClassTeacher.id).where(
                    ClassTeacher.institution_id == self.inst_id,
                    ClassTeacher.class_id == cls.id,
                    ClassTeacher.teacher_id == self.actor.id,
                )
            ).first()
            if not assigned:
                raise HTTPException(status_code=404, detail="Sınıf bulunamadı.")
            return cls
        if self.actor.role == "student":
            enrolled = self.db.execute(
                select(ClassStudent.id).where(
                    ClassStudent.institution_id == self.inst_id,
                    ClassStudent.class_id == cls.id,
                    ClassStudent.student_id == self.actor.id,
                )
            ).first()
            if not enrolled:
                raise HTTPException(status_code=404, detail="Sınıf bulunamadı.")
            return cls

        raise HTTPException(status_code=404, detail="Sınıf bulunamadı.")

    def get_accessible_student_or_404(self, student_id: str) -> User:
        self.ensure_not_super_admin_content_access()
        if self.is_individual:
            student = self.db.execute(
                select(User).where(
                    User.id == student_id,
                    User.institution_id.is_(None),
                    User.account_type == "individual",
                    User.role == "student",
                )
            ).scalar_one_or_none()
            if not student:
                raise HTTPException(status_code=404, detail="Öğrenci bulunamadı.")
            if self.actor.role == "student":
                if student.id != self.actor.id:
                    raise HTTPException(status_code=404, detail="Öğrenci bulunamadı.")
                return student
            if self.actor.role == "parent":
                linked = self.db.execute(
                    select(ParentStudent.id).where(
                        ParentStudent.institution_id.is_(None),
                        ParentStudent.parent_id == self.actor.id,
                        ParentStudent.student_id == student.id,
                    )
                ).first()
                if not linked:
                    raise HTTPException(status_code=404, detail="Öğrenci bulunamadı.")
                return student
            raise HTTPException(status_code=404, detail="Öğrenci bulunamadı.")

        student = self.db.execute(
            select(User).where(
                User.id == student_id,
                User.institution_id == self.inst_id,
                User.role == "student",
            )
        ).scalar_one_or_none()
        if not student:
            raise HTTPException(status_code=404, detail="Öğrenci bulunamadı.")

        if self.actor.role in ("school_admin", "school_staff"):
            return student
        if self.actor.role == "student":
            if student.id != self.actor.id:
                raise HTTPException(status_code=404, detail="Öğrenci bulunamadı.")
            return student
        if self.actor.role == "teacher":
            assigned_ids = self.get_teacher_assigned_class_ids()
            if not assigned_ids:
                raise HTTPException(status_code=404, detail="Öğrenci bulunamadı.")
            in_class = self.db.execute(
                select(ClassStudent.id).where(
                    ClassStudent.institution_id == self.inst_id,
                    ClassStudent.student_id == student.id,
                    ClassStudent.class_id.in_(assigned_ids),
                )
            ).first()
            if not in_class:
                raise HTTPException(status_code=404, detail="Öğrenci bulunamadı.")
            return student
        if self.actor.role == "parent":
            linked = self.db.execute(
                select(ParentStudent.id).where(
                    ParentStudent.institution_id == self.inst_id,
                    ParentStudent.parent_id == self.actor.id,
                    ParentStudent.student_id == student.id,
                )
            ).first()
            if not linked:
                raise HTTPException(status_code=404, detail="Öğrenci bulunamadı.")
            return student

        raise HTTPException(status_code=404, detail="Öğrenci bulunamadı.")

    def get_institution_user_or_404(self, user_id: str) -> User:
        self.ensure_not_super_admin_content_access()
        u = self.db.execute(
            select(User).where(
                User.id == user_id,
                User.institution_id == self.inst_id,
            )
        ).scalar_one_or_none()
        if not u:
            raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı.")
        return u

    # ------------------------------------------------------------------
    # Proje İşlemleri
    # ------------------------------------------------------------------
    def list_projects(self) -> List[SavedProjectEntry]:
        self.ensure_not_super_admin_content_access()
        return get_saved_projects_for_user(self.db, self.actor)

    def get_project_or_404(self, project_id: str) -> SavedProjectEntry:
        self.ensure_not_super_admin_content_access()
        row = get_scoped_project_or_none(self.db, self.actor, project_id)
        if not row:
            raise HTTPException(status_code=404, detail="Proje bulunamadı.")
        owner = self.db.get(User, row.owner_student_id)
        return project_row_to_entry(row, owner_name=owner.display_name if owner else None)

    def get_project_row_or_404(self, project_id: str) -> Project:
        self.ensure_not_super_admin_content_access()
        row = get_scoped_project_or_none(self.db, self.actor, project_id)
        if not row:
            raise HTTPException(status_code=404, detail="Proje bulunamadı.")
        return row

    def save_own_project(
        self,
        project: ProjeTasarimi,
        prompt: str = "",
        project_id: Optional[str] = None,
        badge: str = "AI Tasarımım ✨",
        status: Optional[str] = None,
    ) -> SavedProjectEntry:
        self.ensure_not_super_admin_content_access()
        if self.actor.role != "student":
            raise HTTPException(
                status_code=403,
                detail="Proje içeriği yalnızca projenin sahibi olan öğrenci tarafından oluşturulabilir veya değiştirilebilir.",
            )
        saved = save_student_project(
            db=self.db,
            student=self.actor,
            project=project,
            prompt=prompt,
            project_id=project_id,
            badge=badge,
            status=status,
        )
        if not saved:
            raise HTTPException(status_code=404, detail="Proje bulunamadı.")
        self.db.commit()
        return saved

    def delete_project_or_404(self, project_id: str, ip_address: Optional[str] = None) -> bool:
        self.ensure_not_super_admin_content_access()
        if self.actor.role not in ("student", "school_admin", "school_staff"):
            raise HTTPException(status_code=403, detail="Proje silme yetkiniz bulunmuyor.")
        deleted = delete_student_project(self.db, self.actor, project_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Proje bulunamadı.")
        record_audit_event(
            db=self.db,
            action="project.delete",
            actor=self.actor,
            target_type="project",
            target_id=project_id,
            metadata={"status": "deleted"},
            ip_address=ip_address,
        )
        self.db.commit()
        return True

    def submit_project(self, project_id: str) -> SavedProjectEntry:
        if self.actor.role != "student":
            raise HTTPException(status_code=403, detail="Yalnızca öğrenci kendi projesini paylaşabilir.")
        row = self.get_project_row_or_404(project_id)
        if row.owner_student_id != self.actor.id:
            raise HTTPException(status_code=404, detail="Proje bulunamadı.")
        row.status = "submitted"

        # Bireysel öğrenci projesini paylaştığında bağlı velilere anında uygulama içi bildirim gider
        if self.is_individual:
            parent_links = self.db.execute(
                select(ParentStudent).where(
                    ParentStudent.institution_id.is_(None),
                    ParentStudent.student_id == self.actor.id,
                )
            ).scalars().all()
            for pl in parent_links:
                self.db.add(
                    Notification(
                        institution_id=None,
                        recipient_user_id=pl.parent_id,
                        title="🚀 Çocuğunuz Yeni Bir Proje Paylaştı!",
                        message=f"{self.actor.display_name}, '{row.title}' adlı Arduino projesini sizinle paylaştı! İnceleyip tebrik notu bırakabilirsiniz ✨",
                        notification_type="project_shared_with_parent",
                        related_project_id=row.id,
                    )
                )

        self.db.commit()
        return project_row_to_entry(row, owner_name=self.actor.display_name)

    def approve_project(
        self,
        project_id: str,
        teacher_note: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> SavedProjectEntry:
        if self.actor.role not in ("teacher", "school_admin", "school_staff"):
            raise HTTPException(status_code=403, detail="Projeyi onaylama yetkiniz bulunmuyor.")
        row = self.get_project_row_or_404(project_id)
        row.status = "approved"
        row.approved_by_id = self.actor.id
        row.approved_at = datetime.now(timezone.utc)
        if teacher_note is not None:
            row.teacher_note = teacher_note.strip()

        owner = self.db.get(User, row.owner_student_id)
        owner_name = owner.display_name if owner else "Öğrenciniz"

        # Eşleşmiş velilere uygulama içi bildirim gönder
        parent_links = self.db.execute(
            select(ParentStudent).where(
                ParentStudent.institution_id == self.inst_id,
                ParentStudent.student_id == row.owner_student_id,
            )
        ).scalars().all()
        for pl in parent_links:
            self.db.add(
                Notification(
                    institution_id=self.inst_id,
                    recipient_user_id=pl.parent_id,
                    title="🎉 Yeni Öğretmen Onaylı Proje!",
                    message=f"{owner_name} adlı öğrencinin '{row.title}' projesi öğretmeni tarafından onaylandı!",
                    notification_type="project_approved",
                    related_project_id=row.id,
                )
            )

        record_audit_event(
            db=self.db,
            action="project.approve",
            actor=self.actor,
            target_type="project",
            target_id=row.id,
            metadata={"status": "approved"},
            ip_address=ip_address,
        )
        self.db.commit()
        return project_row_to_entry(row, owner_name=owner.display_name if owner else None)

    # ------------------------------------------------------------------
    # Sınıf Envanteri
    # ------------------------------------------------------------------
    def get_class_inventory(self, class_id: str) -> List[Dict[str, Any]]:
        cls = self.get_accessible_class_or_404(class_id)
        items = self.db.execute(
            select(Inventory)
            .where(Inventory.institution_id == self.inst_id, Inventory.class_id == cls.id)
            .order_by(Inventory.component_key.asc())
        ).scalars().all()
        return [
            {
                "id": i.id,
                "class_id": cls.id,
                "component_key": i.component_key,
                "quantity": i.quantity,
            }
            for i in items
        ]

    def replace_class_inventory(
        self,
        class_id: str,
        items: List[Dict[str, Any]],
        ip_address: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if self.actor.role not in ("teacher", "school_admin", "school_staff"):
            raise HTTPException(status_code=403, detail="Sınıf envanterini düzenleme yetkiniz yok.")
        cls = self.get_accessible_class_or_404(class_id)

        self.db.execute(
            delete(Inventory).where(
                Inventory.institution_id == self.inst_id,
                Inventory.class_id == cls.id,
            )
        )
        cleaned_count = 0
        seen_keys = set()
        for raw in items:
            key = str(raw.get("component_key") or "").strip().upper()
            qty = int(raw.get("quantity", 1))
            if not key or qty <= 0 or key in seen_keys:
                continue
            seen_keys.add(key)
            self.db.add(
                Inventory(
                    institution_id=self.inst_id,
                    class_id=cls.id,
                    component_key=key,
                    quantity=qty,
                    updated_by=self.actor.id,
                )
            )
            cleaned_count += 1

        record_audit_event(
            db=self.db,
            action="inventory.update",
            actor=self.actor,
            target_type="class",
            target_id=cls.id,
            metadata={"component_count": cleaned_count},
            ip_address=ip_address,
        )
        self.db.commit()
        return self.get_class_inventory(cls.id)

    def get_student_active_inventory_keys(self) -> List[str]:
        if self.actor.role != "student":
            raise HTTPException(status_code=403, detail="Bu uç yalnız öğrenciler içindir.")

        if self.is_individual:
            rows = self.db.execute(
                select(UserInventory.component_key)
                .where(
                    UserInventory.user_id == self.actor.id,
                    UserInventory.quantity > 0,
                )
                .order_by(UserInventory.component_key.asc())
            ).scalars().all()
            keys = list(dict.fromkeys(rows))
            if not keys:
                return ["ARDUINO_UNO", "BREADBOARD", "LED_RED", "RESISTOR_220", "LDR_SENSOR", "BUZZER"]
            for base_part in ("ARDUINO_UNO", "BREADBOARD"):
                if base_part not in keys:
                    keys.insert(0, base_part)
            return keys

        class_ids = self.db.execute(
            select(ClassStudent.class_id).where(
                ClassStudent.institution_id == self.inst_id,
                ClassStudent.student_id == self.actor.id,
            )
        ).scalars().all()
        if not class_ids:
            return ["ARDUINO_UNO", "BREADBOARD", "LED_RED", "RESISTOR_220"]
        rows = self.db.execute(
            select(Inventory.component_key).where(
                Inventory.institution_id == self.inst_id,
                Inventory.class_id.in_(class_ids),
                Inventory.quantity > 0,
            )
        ).scalars().all()
        keys = list(dict.fromkeys(rows))
        if not keys:
            return ["ARDUINO_UNO", "BREADBOARD", "LED_RED", "RESISTOR_220"]
        for base_part in ("ARDUINO_UNO", "BREADBOARD"):
            if base_part not in keys:
                keys.insert(0, base_part)
        return keys

    # ------------------------------------------------------------------
    # Kurum İçi Kullanıcı / Sınıf / Eşleştirme Yönetimi
    # ------------------------------------------------------------------
    def create_institution_user(
        self,
        role: str,
        display_name: str,
        username: Optional[str] = None,
        email: Optional[str] = None,
        password: Optional[str] = None,
        pin: Optional[str] = None,
        avatar: str = "🤖",
        ip_address: Optional[str] = None,
    ) -> User:
        if self.actor.role not in ("school_admin", "school_staff"):
            raise HTTPException(status_code=403, detail="Kullanıcı ekleme yetkiniz yok.")
        allowed_target_roles = {"teacher", "student", "parent", "school_staff"}
        if self.actor.role == "school_admin":
            allowed_target_roles.add("school_admin")
        if role not in allowed_target_roles:
            raise HTTPException(status_code=403, detail=f"'{role}' rolünde kullanıcı oluşturamazsınız.")

        clean_name = (display_name or "").strip()
        if not clean_name:
            raise HTTPException(status_code=400, detail="Görünen ad boş olamaz.")

        if role == "student":
            if email and email.strip():
                raise HTTPException(
                    status_code=400,
                    detail="KVKK gereği öğrenciler için e-posta adresi toplanamaz.",
                )
            clean_pin = (pin or "").strip()
            if not validate_pin_format(clean_pin):
                raise HTTPException(status_code=400, detail="Öğrenci için 4-6 haneli sayısal PIN belirlenmelidir.")
            new_user = User(
                institution_id=self.inst_id,
                role="student",
                username=None,
                email=None,
                display_name=clean_name,
                avatar=avatar or "🧑‍🚀",
                pin_hash=hash_secret(clean_pin),
                is_active=True,
            )
        else:
            clean_uname = (username or "").strip() or None
            clean_email = (email or "").strip().lower() or None
            if not clean_uname and not clean_email:
                raise HTTPException(status_code=400, detail="Yetişkin kullanıcılar için kullanıcı adı veya e-posta zorunludur.")
            if not password or len(password) < 8:
                raise HTTPException(status_code=400, detail="Yetişkin parolası en az 8 karakter olmalıdır.")

            if clean_uname:
                dup = self.db.execute(select(User.id).where(User.username == clean_uname)).first()
                if dup:
                    raise HTTPException(status_code=409, detail="Bu kullanıcı adı zaten kullanımda.")
            if clean_email:
                dup_e = self.db.execute(select(User.id).where(User.email == clean_email)).first()
                if dup_e:
                    raise HTTPException(status_code=409, detail="Bu e-posta adresi zaten kullanımda.")

            new_user = User(
                institution_id=self.inst_id,
                role=role,
                username=clean_uname,
                email=clean_email,
                display_name=clean_name,
                avatar=avatar or "👩‍🏫",
                password_hash=hash_secret(password),
                is_active=True,
            )

        self.db.add(new_user)
        self.db.flush()
        record_audit_event(
            db=self.db,
            action="user.create",
            actor=self.actor,
            target_type="user",
            target_id=new_user.id,
            metadata={"role": role, "status": "created"},
            ip_address=ip_address,
        )
        self.db.commit()
        return new_user

    def create_classroom(
        self,
        name: str,
        grade_level: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> Classroom:
        if self.actor.role not in ("school_admin", "school_staff"):
            raise HTTPException(status_code=403, detail="Sınıf oluşturma yetkiniz yok.")
        clean_name = (name or "").strip()
        if not clean_name:
            raise HTTPException(status_code=400, detail="Sınıf adı boş olamaz.")

        code = generate_join_code(6)
        while self.db.execute(select(Classroom.id).where(Classroom.join_code == code)).first():
            code = generate_join_code(6)

        cls = Classroom(
            institution_id=self.inst_id,
            name=clean_name,
            grade_level=(grade_level or "").strip() or None,
            join_code=code,
            is_active=True,
        )
        self.db.add(cls)
        self.db.flush()
        record_audit_event(
            db=self.db,
            action="class.create",
            actor=self.actor,
            target_type="class",
            target_id=cls.id,
            metadata={"status": "created"},
            ip_address=ip_address,
        )
        self.db.commit()
        return cls

    def regenerate_class_join_code(self, class_id: str, ip_address: Optional[str] = None) -> Classroom:
        if self.actor.role not in ("teacher", "school_admin", "school_staff"):
            raise HTTPException(status_code=403, detail="Sınıf kodu üretme yetkiniz yok.")
        cls = self.get_accessible_class_or_404(class_id)
        code = generate_join_code(6)
        while self.db.execute(select(Classroom.id).where(Classroom.join_code == code)).first():
            code = generate_join_code(6)
        cls.join_code = code
        record_audit_event(
            db=self.db,
            action="class.regenerate_code",
            actor=self.actor,
            target_type="class",
            target_id=cls.id,
            metadata={"status": "rotated"},
            ip_address=ip_address,
        )
        self.db.commit()
        return cls

    def has_active_parent_consent(self, student_id: str) -> bool:
        if self.is_individual:
            hit = self.db.execute(
                select(Consent.id).where(
                    Consent.institution_id.is_(None),
                    Consent.student_id == student_id,
                    Consent.is_active.is_(True),
                )
            ).first()
            return bool(hit)
        hit = self.db.execute(
            select(Consent.id).where(
                Consent.institution_id == self.inst_id,
                Consent.student_id == student_id,
                Consent.is_active.is_(True),
            )
        ).first()
        return bool(hit)


def get_scoped_repo(
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> ScopedRepository:
    return ScopedRepository(db=db, actor=actor)
