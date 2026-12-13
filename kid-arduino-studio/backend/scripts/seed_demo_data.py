"""
Pilot & Demo Seed Scripti:
2 ayrı kurum oluşturur; her kurumda müdür (school_admin), müdür yardımcısı (school_staff),
öğretmen (teacher), sınıf, sınıf envanteri, 2 öğrenci (student) ve veli (parent) kurar.

Güvenlik kuralı gereği kod içinde sabit parola tutulmaz; çalışma anında kriptografik
rastgele parolalar ve PIN kodları üretilir (veya CLI/env üzerinden alınır).
"""

import argparse
import json
import os
import secrets
import sys
from typing import Any, Dict, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select

from app.auth.security import generate_join_code, generate_random_pin, hash_secret
from app.db.models import (
    Classroom,
    ClassStudent,
    ClassTeacher,
    Institution,
    Inventory,
    ParentStudent,
    User,
)
from app.db.session import get_session_local, init_db, reset_db_engine

STARTER_INVENTORY = [
    ("ARDUINO_UNO", 10),
    ("BREADBOARD", 10),
    ("LED_RED", 20),
    ("LED_GREEN", 20),
    ("RESISTOR_220", 30),
    ("RESISTOR_10K", 20),
    ("LDR_SENSOR", 10),
    ("HCSR04", 10),
    ("BUZZER", 10),
    ("SERVO_SG90", 8),
]


def seed_two_institutions(
    adult_password: Optional[str] = None,
    database_url: Optional[str] = None,
    create_super_admin: bool = True,
) -> Dict[str, Any]:
    if database_url:
        reset_db_engine(database_url)
    init_db()

    eff_password = (
        adult_password
        or os.getenv("SEED_ADULT_PASSWORD")
        or f"Atolye_{secrets.token_urlsafe(8)}!9"
    )

    summary: Dict[str, Any] = {
        "generated_adult_password": eff_password,
        "super_admin": None,
        "institutions": [],
    }

    specs = [
        {
            "slug": "ataturk-bilsem",
            "name": "Atatürk Bilim ve Sanat Merkezi",
            "admin_username": "mudur_ataturk",
            "admin_name": "Ahmet Müdür (Kurum A)",
            "staff_username": "muduryrd_ataturk",
            "staff_name": "Selin Müdür Yrd. (Kurum A)",
            "teacher_username": "ogretmen_ataturk",
            "teacher_name": "Ayşe Öğretmen (Kurum A)",
            "parent_username": "veli_ataturk",
            "parent_name": "Mehmet Veli (Elif'in Velisi)",
            "class_name": "5-A Mucitler",
            "students": [
                ("Elif", "🦄"),
                ("Kerem", "🧑‍🚀"),
            ],
        },
        {
            "slug": "cumhuriyet-robotik",
            "name": "Cumhuriyet Robotik Akademisi",
            "admin_username": "mudur_cumhuriyet",
            "admin_name": "Zeynep Müdür (Kurum B)",
            "staff_username": "muduryrd_cumhuriyet",
            "staff_name": "emre Müdür Yrd. (Kurum B)",
            "teacher_username": "ogretmen_cumhuriyet",
            "teacher_name": "Burak Öğretmen (Kurum B)",
            "parent_username": "veli_cumhuriyet",
            "parent_name": "Fatma Veli (Defne'nin Velisi)",
            "class_name": "6-B Kaşifler",
            "students": [
                ("Defne", "🦊"),
                ("Bora", "🤖"),
            ],
        },
    ]

    session_factory = get_session_local()
    with session_factory() as db:
        if create_super_admin:
            sadmin = db.execute(select(User).where(User.role == "super_admin")).scalar_one_or_none()
            if not sadmin:
                sadmin = User(
                    institution_id=None,
                    role="super_admin",
                    username="sistem_yoneticisi",
                    display_name="Sistem Yöneticisi",
                    avatar="🛡️",
                    password_hash=hash_secret(eff_password),
                    is_active=True,
                )
                db.add(sadmin)
                db.flush()
            summary["super_admin"] = {"id": sadmin.id, "username": sadmin.username}

        for sp in specs:
            inst = db.execute(select(Institution).where(Institution.slug == sp["slug"])).scalar_one_or_none()
            if not inst:
                inst = Institution(
                    name=sp["name"],
                    slug=sp["slug"],
                    status="active",
                    daily_message_limit=500,
                    daily_project_limit=200,
                )
                db.add(inst)
                db.flush()

            def _ensure_adult(uname: str, role: str, dname: str, avatar: str) -> User:
                u = db.execute(select(User).where(User.username == uname)).scalar_one_or_none()
                if not u:
                    u = User(
                        institution_id=inst.id,
                        role=role,
                        username=uname,
                        email=None,
                        display_name=dname,
                        avatar=avatar,
                        password_hash=hash_secret(eff_password),
                        is_active=True,
                    )
                    db.add(u)
                    db.flush()
                return u

            school_admin = _ensure_adult(sp["admin_username"], "school_admin", sp["admin_name"], "🏫")
            school_staff = _ensure_adult(sp["staff_username"], "school_staff", sp["staff_name"], "📋")
            teacher = _ensure_adult(sp["teacher_username"], "teacher", sp["teacher_name"], "👩‍🏫")
            parent = _ensure_adult(sp["parent_username"], "parent", sp["parent_name"], "👪")

            cls = db.execute(
                select(Classroom).where(
                    Classroom.institution_id == inst.id,
                    Classroom.name == sp["class_name"],
                )
            ).scalar_one_or_none()
            if not cls:
                code = generate_join_code(6)
                while db.execute(select(Classroom.id).where(Classroom.join_code == code)).first():
                    code = generate_join_code(6)
                cls = Classroom(
                    institution_id=inst.id,
                    name=sp["class_name"],
                    grade_level="5-6",
                    join_code=code,
                    is_active=True,
                )
                db.add(cls)
                db.flush()

            if not db.execute(
                select(ClassTeacher.id).where(ClassTeacher.class_id == cls.id, ClassTeacher.teacher_id == teacher.id)
            ).first():
                db.add(ClassTeacher(institution_id=inst.id, class_id=cls.id, teacher_id=teacher.id))

            # Başlangıç sınıf envanterini ekle
            for comp_key, qty in STARTER_INVENTORY:
                if not db.execute(
                    select(Inventory.id).where(Inventory.class_id == cls.id, Inventory.component_key == comp_key)
                ).first():
                    db.add(
                        Inventory(
                            institution_id=inst.id,
                            class_id=cls.id,
                            component_key=comp_key,
                            quantity=qty,
                            updated_by=teacher.id,
                        )
                    )

            seeded_students = []
            for idx, (stu_name, stu_av) in enumerate(sp["students"]):
                pin_plain = generate_random_pin(4)
                stu = db.execute(
                    select(User).where(
                        User.institution_id == inst.id,
                        User.role == "student",
                        User.display_name == stu_name,
                    )
                ).scalar_one_or_none()
                if not stu:
                    stu = User(
                        institution_id=inst.id,
                        role="student",
                        username=None,
                        email=None,
                        display_name=stu_name,
                        avatar=stu_av,
                        pin_hash=hash_secret(pin_plain),
                        is_active=True,
                    )
                    db.add(stu)
                    db.flush()
                else:
                    stu.pin_hash = hash_secret(pin_plain)
                    db.flush()

                if not db.execute(
                    select(ClassStudent.id).where(ClassStudent.class_id == cls.id, ClassStudent.student_id == stu.id)
                ).first():
                    db.add(ClassStudent(institution_id=inst.id, class_id=cls.id, student_id=stu.id))

                # İlk öğrenciyi veli ile eşleştir
                if idx == 0 and not db.execute(
                    select(ParentStudent.id).where(
                        ParentStudent.parent_id == parent.id,
                        ParentStudent.student_id == stu.id,
                    )
                ).first():
                    db.add(ParentStudent(institution_id=inst.id, parent_id=parent.id, student_id=stu.id))

                seeded_students.append(
                    {
                        "id": stu.id,
                        "display_name": stu.display_name,
                        "avatar": stu.avatar,
                        "pin": pin_plain,
                    }
                )

            summary["institutions"].append(
                {
                    "id": inst.id,
                    "name": inst.name,
                    "slug": inst.slug,
                    "school_admin": {"id": school_admin.id, "username": school_admin.username},
                    "school_staff": {"id": school_staff.id, "username": school_staff.username},
                    "teacher": {"id": teacher.id, "username": teacher.username},
                    "parent": {"id": parent.id, "username": parent.username},
                    "class": {"id": cls.id, "name": cls.name, "join_code": cls.join_code},
                    "students": seeded_students,
                }
            )

        db.commit()

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed 2 isolated demo institutions for Kid Arduino Studio.")
    parser.add_argument("--password", default=None, help="Optional adult password (generated randomly if omitted)")
    parser.add_argument("--database-url", default=None, help="Optional DATABASE_URL override")
    args = parser.parse_args()

    result = seed_two_institutions(adult_password=args.password, database_url=args.database_url)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
