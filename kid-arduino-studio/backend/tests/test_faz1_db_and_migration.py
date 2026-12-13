"""
Faz 1 Testleri: SQLAlchemy 2.x modelleri, Alembic migrasyonu, kısıtlar ve JSON->SQLite migrasyonu.
"""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from app.db.models import AILog, Institution, Project, User
from app.db.session import get_engine, get_session_local, reset_db_engine
from scripts.migrate_json_to_sqlite import migrate_json_files


class TestFaz1DatabaseAndMigration(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_faz1.db").replace("\\", "/")
        self.db_url = f"sqlite:///{self.db_path}"
        self.prev_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = self.db_url
        reset_db_engine(self.db_url)

    def tearDown(self):
        reset_db_engine("sqlite:///:memory:")
        if self.prev_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = self.prev_db_url
        self.temp_dir.cleanup()

    def test_alembic_upgrade_creates_all_required_tables(self):
        backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        alembic_cfg = Config(os.path.join(backend_dir, "alembic.ini"))
        alembic_cfg.set_main_option("script_location", os.path.join(backend_dir, "alembic"))
        alembic_cfg.set_main_option("sqlalchemy.url", self.db_url)

        command.upgrade(alembic_cfg, "head")

        engine = get_engine()
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())

        expected_tables = {
            "institutions",
            "users",
            "user_sessions",
            "classes",
            "class_teachers",
            "class_students",
            "parent_students",
            "consents",
            "inventories",
            "projects",
            "media",
            "notifications",
            "usage_counters",
            "ai_logs",
            "audit_log",
            "system_settings",
        }
        self.assertTrue(expected_tables.issubset(tables), f"Eksik tablolar: {expected_tables - tables}")

    def test_student_email_prohibited_and_institution_required_constraints(self):
        backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        alembic_cfg = Config(os.path.join(backend_dir, "alembic.ini"))
        alembic_cfg.set_main_option("script_location", os.path.join(backend_dir, "alembic"))
        alembic_cfg.set_main_option("sqlalchemy.url", self.db_url)
        command.upgrade(alembic_cfg, "head")

        session_factory = get_session_local()
        with session_factory() as db:
            inst = Institution(name="Atatürk Ortaokulu", slug="ataturk-ortaokulu")
            db.add(inst)
            db.commit()

            # Öğrenciye e-posta girilmesi DB seviyesinde engellenmeli (KVKK veri minimizasyonu)
            with self.assertRaises(IntegrityError):
                bad_student = User(
                    institution_id=inst.id,
                    role="student",
                    email="cocuk@okul.edu.tr",
                    display_name="Ali",
                )
                db.add(bad_student)
                db.commit()
            db.rollback()

            # Kurumsuz öğretmen eklenmesi engellenmeli
            with self.assertRaises(IntegrityError):
                orphan_teacher = User(
                    institution_id=None,
                    role="teacher",
                    username="ogretmen_kurumsuz",
                    display_name="Öğretmen",
                )
                db.add(orphan_teacher)
                db.commit()
            db.rollback()

    def test_one_time_json_migration_assigns_demo_institution_idempotently(self):
        projects_json = os.path.join(self.temp_dir.name, "saved_projects.json")
        logs_json = os.path.join(self.temp_dir.name, "ai_logs.json")

        sample_projects = [
            {
                "id": "proj_legacy_001",
                "created_at": "30.11.2026 10:00",
                "prompt": "Karanlıkta yanan lamba",
                "is_preset": False,
                "badge": "AI Tasarımım ✨",
                "difficulty": "Kolay Seviye",
                "project": {
                    "proje_adi": "Gece Lambası",
                    "karsilama_mesaji": "Harika!",
                    "gerekli_parcalar": ["ARDUINO_UNO", "LED_RED", "RESISTOR_220"],
                    "netlist": {
                        "board": "arduino-uno",
                        "components": [{"id": "led1", "type": "wokwi-led", "props": {"color": "red"}, "label": "LED"}],
                        "connections": [{"from": "uno.D13", "to": "led1.A", "color": "red"}],
                    },
                    "arduino_kodu": "void setup() {}\nvoid loop() {}\n",
                },
            }
        ]
        sample_logs = [
            {
                "id": "log_legacy_001",
                "timestamp": "30.11.2026 10:01:00",
                "stage": "One-Shot",
                "model": "ollama/qwen2.5-coder:1.5b",
                "provider": "ollama",
                "duration_ms": 250,
                "status": "SUCCESS",
                "user_goal": "Gece lambası",
                "system_prompt": "sys",
                "user_prompt": "usr",
                "raw_response": "{}",
                "notes": ["ok"],
                "prompt_tokens": 100,
                "completion_tokens": 50,
                "total_tokens": 150,
            }
        ]

        with open(projects_json, "w", encoding="utf-8") as f:
            json.dump(sample_projects, f, ensure_ascii=False)
        with open(logs_json, "w", encoding="utf-8") as f:
            json.dump(sample_logs, f, ensure_ascii=False)

        first_run = migrate_json_files(
            projects_file=projects_json,
            ai_logs_file=logs_json,
            database_url=self.db_url,
        )
        self.assertEqual(first_run["migrated_projects"], 1)
        self.assertEqual(first_run["migrated_logs"], 1)

        # İkinci çalıştırmada mükerrer kayıt oluşmamalı
        second_run = migrate_json_files(
            projects_file=projects_json,
            ai_logs_file=logs_json,
            database_url=self.db_url,
        )
        self.assertEqual(second_run["migrated_projects"], 0)
        self.assertEqual(second_run["migrated_logs"], 0)

        session_factory = get_session_local()
        with session_factory() as db:
            proj = db.get(Project, "proj_legacy_001")
            self.assertIsNotNone(proj)
            self.assertEqual(proj.institution_id, "inst_demo_kurum")
            self.assertEqual(proj.owner_student_id, "user_demo_student")

            log = db.get(AILog, "log_legacy_001")
            self.assertIsNotNone(log)
            self.assertEqual(log.institution_id, "inst_demo_kurum")
            self.assertEqual(log.user_id, "user_demo_student")


if __name__ == "__main__":
    unittest.main()
