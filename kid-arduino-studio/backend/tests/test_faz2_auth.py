"""
Faz 2 Testleri: Yetişkin (Argon2 parola + JWT/httpOnly cookie + CSRF + kilitlenme)
ve Öğrenci (Sınıf kodu + Avatar/İsim + PIN + yanlış PIN bekleme + öğretmen PIN sıfırlama) doğrulaması.
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient

from app.auth.security import hash_secret
from app.config import CSRF_HEADER_NAME, SESSION_COOKIE_NAME
from app.db.models import Classroom, ClassStudent, Institution, User
from app.db.session import get_session_local, init_db, reset_db_engine
from app.services.auth_service import clear_rate_limit_cache, reset_student_pin_for_actor
from main import app
from scripts.create_super_admin import create_super_admin_user


class TestFaz2Authentication(unittest.TestCase):
    def setUp(self):
        clear_rate_limit_cache()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_faz2.db").replace("\\", "/")
        self.db_url = f"sqlite:///{self.db_path}"
        self.prev_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = self.db_url
        reset_db_engine(self.db_url)
        init_db()

        session_factory = get_session_local()
        with session_factory() as db:
            inst = Institution(id="inst_a", name="Bilim İlkokulu", slug="bilim-ilkokulu", status="active")
            db.add(inst)
            db.flush()

            teacher = User(
                id="teacher_a",
                institution_id=inst.id,
                role="teacher",
                username="ogretmen_ayse",
                email="ayse@bilim.edu.tr",
                display_name="Ayşe Öğretmen",
                avatar="👩‍🏫",
                password_hash=hash_secret("GucLuParola123!"),
                is_active=True,
            )
            student = User(
                id="student_a1",
                institution_id=inst.id,
                role="student",
                username=None,
                email=None,
                display_name="Zeynep",
                avatar="🦄",
                pin_hash=hash_secret("4826"),
                is_active=True,
            )
            cls = Classroom(
                id="class_5a",
                institution_id=inst.id,
                name="5-A Mucitler",
                grade_level="5",
                join_code="MUCIT5",
                is_active=True,
            )
            db.add_all([teacher, student, cls])
            db.flush()
            db.add(ClassStudent(institution_id=inst.id, class_id=cls.id, student_id=student.id))
            db.commit()

    def tearDown(self):
        clear_rate_limit_cache()
        reset_db_engine("sqlite:///:memory:")
        if self.prev_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = self.prev_db_url
        self.temp_dir.cleanup()

    def test_adult_login_sets_httponly_cookie_and_enforces_csrf(self):
        client = TestClient(app)
        resp = client.post(
            "/api/auth/login",
            json={"identifier": "ayse@bilim.edu.tr", "password": "GucLuParola123!"},
        )
        self.assertEqual(resp.status_code, 200)
        set_cookie_hdr = resp.headers.get("set-cookie", "").lower()
        self.assertIn(SESSION_COOKIE_NAME.lower(), set_cookie_hdr)
        self.assertIn("httponly", set_cookie_hdr)
        self.assertIn("samesite=lax", set_cookie_hdr)

        csrf_token = resp.json()["csrf_token"]
        me_resp = client.get("/api/auth/me")
        self.assertEqual(me_resp.status_code, 200)
        self.assertEqual(me_resp.json()["user"]["role"], "teacher")

        # CSRF başlığı olmadan durum değiştiren POST (/api/auth/logout) 403 dönmeli
        no_csrf_logout = client.post("/api/auth/logout")
        self.assertEqual(no_csrf_logout.status_code, 403)

        # Doğru CSRF başlığı ile çıkış başarılı olmalı ve oturum iptal edilmeli
        ok_logout = client.post("/api/auth/logout", headers={CSRF_HEADER_NAME: csrf_token})
        self.assertEqual(ok_logout.status_code, 200)

        after_logout = client.get("/api/auth/me")
        self.assertEqual(after_logout.status_code, 401)

    def test_adult_wrong_password_lockout(self):
        client = TestClient(app)
        for _ in range(4):
            r = client.post("/api/auth/login", json={"identifier": "ogretmen_ayse", "password": "yanlis"})
            self.assertEqual(r.status_code, 401)
        # 5. hatalı denemede hesap kilitlenmeli (429)
        fifth = client.post("/api/auth/login", json={"identifier": "ogretmen_ayse", "password": "yanlis"})
        self.assertEqual(fifth.status_code, 429)

        # Kilitliyken doğru parola bile 429 dönmeli
        locked_try = client.post(
            "/api/auth/login",
            json={"identifier": "ogretmen_ayse", "password": "GucLuParola123!"},
        )
        self.assertEqual(locked_try.status_code, 429)

    def test_student_roster_pin_login_cooldown_and_teacher_reset(self):
        client = TestClient(app)

        # 1. Sınıf kodu ile avatar/isim listesini getir (e-posta yok)
        roster = client.get("/api/auth/class-roster", params={"join_code": "mucit5"})
        self.assertEqual(roster.status_code, 200)
        students = roster.json()["students"]
        self.assertEqual(len(students), 1)
        self.assertEqual(students[0]["display_name"], "Zeynep")
        self.assertNotIn("email", students[0])

        # 2. Art arda 3 yanlış PIN denemesinde çocuk dostu bekleme (429) devreye girmeli
        r1 = client.post("/api/auth/student-login", json={"join_code": "MUCIT5", "student_id": "student_a1", "pin": "0000"})
        self.assertEqual(r1.status_code, 401)
        r2 = client.post("/api/auth/student-login", json={"join_code": "MUCIT5", "student_id": "student_a1", "pin": "1111"})
        self.assertEqual(r2.status_code, 401)
        r3 = client.post("/api/auth/student-login", json={"join_code": "MUCIT5", "student_id": "student_a1", "pin": "2222"})
        self.assertEqual(r3.status_code, 429)
        self.assertIn("PIN", r3.json()["detail"])

        # Bekleme süresindeyken doğru PIN bile 429 dönmeli
        during_cooldown = client.post(
            "/api/auth/student-login",
            json={"join_code": "MUCIT5", "student_id": "student_a1", "pin": "4826"},
        )
        self.assertEqual(during_cooldown.status_code, 429)

        # 3. Öğretmen PIN sıfırladığında bekleme kalkmalı ve yeni PIN ile giriş yapılabilmeli
        session_factory = get_session_local()
        with session_factory() as db:
            teacher = db.get(User, "teacher_a")
            student = db.get(User, "student_a1")
            new_pin = reset_student_pin_for_actor(db, teacher, student, explicit_pin="7391")
            self.assertEqual(new_pin, "7391")

        ok_login = client.post(
            "/api/auth/student-login",
            json={"join_code": "MUCIT5", "student_id": "student_a1", "pin": "7391"},
        )
        self.assertEqual(ok_login.status_code, 200)
        self.assertEqual(ok_login.json()["user"]["role"], "student")
        self.assertIsNone(ok_login.json()["user"]["email"])

    def test_cli_create_super_admin(self):
        admin = create_super_admin_user(
            username="root_admin",
            password="SuperSecretPassword!99",
            email="root@kidarduino.local",
            database_url=self.db_url,
        )
        self.assertEqual(admin.role, "super_admin")
        self.assertIsNone(admin.institution_id)

        client = TestClient(app)
        resp = client.post(
            "/api/auth/login",
            json={"identifier": "root_admin", "password": "SuperSecretPassword!99"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["user"]["role"], "super_admin")

    def test_env_initial_super_admin_login_bootstraps_automatically(self):
        prev_u = os.environ.get("INITIAL_SUPER_ADMIN_USERNAME")
        prev_e = os.environ.get("INITIAL_SUPER_ADMIN_EMAIL")
        prev_p = os.environ.get("INITIAL_SUPER_ADMIN_PASSWORD")
        try:
            os.environ["INITIAL_SUPER_ADMIN_USERNAME"] = "env_super_admin"
            os.environ["INITIAL_SUPER_ADMIN_EMAIL"] = "env_admin@example.org"
            os.environ["INITIAL_SUPER_ADMIN_PASSWORD"] = "EnvAdminPass!42"

            client = TestClient(app)
            resp = client.post(
                "/api/auth/login",
                json={"identifier": "env_super_admin", "password": "EnvAdminPass!42"},
            )
            self.assertEqual(resp.status_code, 200, resp.text)
            self.assertEqual(resp.json()["user"]["role"], "super_admin")
            self.assertEqual(resp.json()["user"]["email"], "env_admin@example.org")
        finally:
            for k, v in (
                ("INITIAL_SUPER_ADMIN_USERNAME", prev_u),
                ("INITIAL_SUPER_ADMIN_EMAIL", prev_e),
                ("INITIAL_SUPER_ADMIN_PASSWORD", prev_p),
            ):
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
