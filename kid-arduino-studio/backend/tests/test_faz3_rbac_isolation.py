"""
Faz 3 Testleri: Kurum izolasyonu (404), öğretmen sınıf sınırı (404), öğrenci sahiplik
sınırı (404), veli salt-okunur sınırı (403/404), super_admin içerik yasağı (403),
kimliksiz istekler (401), WebSocket kimlik kontrolü ve daraltılmış CORS.
"""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.auth.security import hash_secret
from app.config import CSRF_HEADER_NAME
from app.db.models import Classroom, ClassStudent, ClassTeacher, Institution, ParentStudent, Project, User
from app.db.session import get_session_local, init_db, reset_db_engine
from app.services.auth_service import clear_rate_limit_cache
from main import app


def make_sample_project_json(title: str = "Gece Lambası") -> str:
    return json.dumps(
        {
            "proje_adi": title,
            "karsilama_mesaji": "Harika!",
            "gerekli_parcalar": ["ARDUINO_UNO", "LED_RED", "RESISTOR_220"],
            "netlist": {
                "board": "arduino-uno",
                "components": [{"id": "led1", "type": "wokwi-led", "props": {"color": "red"}, "label": "LED"}],
                "connections": [{"from": "uno.D13", "to": "led1.A", "color": "red"}],
            },
            "arduino_kodu": "void setup() {}\nvoid loop() {}\n",
        },
        ensure_ascii=False,
    )


class TestFaz3RBACAndIsolation(unittest.TestCase):
    def setUp(self):
        clear_rate_limit_cache()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_faz3.db").replace("\\", "/")
        self.db_url = f"sqlite:///{self.db_path}"
        self.prev_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = self.db_url
        reset_db_engine(self.db_url)
        init_db()

        session_factory = get_session_local()
        with session_factory() as db:
            # Kurum A ve Kurum B
            inst_a = Institution(id="inst_a", name="Kurum A", slug="kurum-a", status="active")
            inst_b = Institution(id="inst_b", name="Kurum B", slug="kurum-b", status="active")
            db.add_all([inst_a, inst_b])
            db.flush()

            super_admin = User(
                id="super_1",
                institution_id=None,
                role="super_admin",
                username="superadmin",
                password_hash=hash_secret("SuperPass123!"),
                display_name="Super Admin",
            )
            admin_a = User(
                id="admin_a",
                institution_id="inst_a",
                role="school_admin",
                username="mudur_a",
                password_hash=hash_secret("MudurPass123!"),
                display_name="Müdür A",
            )
            staff_a = User(
                id="staff_a",
                institution_id="inst_a",
                role="school_staff",
                username="muduryrd_a",
                password_hash=hash_secret("StaffPass123!"),
                display_name="Müdür Yrd A",
            )
            teacher_a1 = User(
                id="teacher_a1",
                institution_id="inst_a",
                role="teacher",
                username="ogretmen_a1",
                password_hash=hash_secret("TeachPass123!"),
                display_name="Öğretmen A1",
            )
            student_a1 = User(
                id="student_a1",
                institution_id="inst_a",
                role="student",
                display_name="Ali A1",
                pin_hash=hash_secret("1234"),
            )
            student_a2 = User(
                id="student_a2",
                institution_id="inst_a",
                role="student",
                display_name="Ece A2",
                pin_hash=hash_secret("5678"),
            )
            parent_a1 = User(
                id="parent_a1",
                institution_id="inst_a",
                role="parent",
                username="veli_a1",
                password_hash=hash_secret("ParentPass123!"),
                display_name="Veli A1",
            )

            # Kurum B varlıkları
            admin_b = User(
                id="admin_b",
                institution_id="inst_b",
                role="school_admin",
                username="mudur_b",
                password_hash=hash_secret("MudurPass123!"),
                display_name="Müdür B",
            )
            student_b1 = User(
                id="student_b1",
                institution_id="inst_b",
                role="student",
                display_name="Can B1",
                pin_hash=hash_secret("4321"),
            )
            db.add_all([super_admin, admin_a, staff_a, teacher_a1, student_a1, student_a2, parent_a1, admin_b, student_b1])
            db.flush()

            class_a1 = Classroom(id="class_a1", institution_id="inst_a", name="5-A", join_code="KODA5A")
            class_a2 = Classroom(id="class_a2", institution_id="inst_a", name="6-B", join_code="KODA6B")
            class_b1 = Classroom(id="class_b1", institution_id="inst_b", name="5-B", join_code="KODB5B")
            db.add_all([class_a1, class_a2, class_b1])
            db.flush()

            # teacher_a1 YALNIZ class_a1'e atanmış (class_a2'ye atanmamış!)
            db.add(ClassTeacher(institution_id="inst_a", class_id="class_a1", teacher_id="teacher_a1"))
            db.add(ClassStudent(institution_id="inst_a", class_id="class_a1", student_id="student_a1"))
            db.add(ClassStudent(institution_id="inst_a", class_id="class_a2", student_id="student_a2"))
            db.add(ClassStudent(institution_id="inst_b", class_id="class_b1", student_id="student_b1"))

            # parent_a1 YALNIZ student_a1 ile eşleşmiş
            db.add(ParentStudent(institution_id="inst_a", parent_id="parent_a1", student_id="student_a1"))

            # Projeler
            db.add_all(
                [
                    Project(
                        id="proj_a1_approved",
                        institution_id="inst_a",
                        owner_student_id="student_a1",
                        class_id="class_a1",
                        title="Ali Onaylı Proje",
                        prompt="Gece lambası",
                        status="approved",
                        project_json=make_sample_project_json("Ali Onaylı Proje"),
                    ),
                    Project(
                        id="proj_a2_draft",
                        institution_id="inst_a",
                        owner_student_id="student_a2",
                        class_id="class_a2",
                        title="Ece Taslak Proje",
                        prompt="Park sensörü",
                        status="submitted",
                        project_json=make_sample_project_json("Ece Taslak Proje"),
                    ),
                    Project(
                        id="proj_b1_approved",
                        institution_id="inst_b",
                        owner_student_id="student_b1",
                        class_id="class_b1",
                        title="Kurum B Projesi",
                        prompt="Alarm",
                        status="approved",
                        project_json=make_sample_project_json("Kurum B Projesi"),
                    ),
                ]
            )
            db.commit()

    def tearDown(self):
        clear_rate_limit_cache()
        reset_db_engine("sqlite:///:memory:")
        if self.prev_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = self.prev_db_url
        self.temp_dir.cleanup()

    def _login_adult(self, username: str, password: str) -> TestClient:
        client = TestClient(app)
        resp = client.post("/api/auth/login", json={"identifier": username, "password": password})
        self.assertEqual(resp.status_code, 200, resp.text)
        client.headers[CSRF_HEADER_NAME] = resp.json()["csrf_token"]
        return client

    def _login_student(self, join_code: str, student_id: str, pin: str) -> TestClient:
        client = TestClient(app)
        resp = client.post(
            "/api/auth/student-login",
            json={"join_code": join_code, "student_id": student_id, "pin": pin},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        client.headers[CSRF_HEADER_NAME] = resp.json()["csrf_token"]
        return client

    def test_unauthenticated_requests_return_401_and_health_is_public(self):
        anon = TestClient(app)
        self.assertEqual(anon.get("/api/health").status_code, 200)
        for path in ("/api/projects", "/api/models", "/api/ports", "/api/ai-logs", "/api/audit-logs"):
            self.assertEqual(anon.get(path).status_code, 401, f"{path} 401 dönmeli")
        self.assertEqual(anon.post("/api/upload", json={"code": "void setup(){} void loop(){}"}).status_code, 401)

        # Kimliksiz WebSocket /ws/serial reddedilmeli
        with self.assertRaises(WebSocketDisconnect):
            with anon.websocket_connect("/ws/serial"):
                pass

    def test_cross_institution_access_returns_404_for_all_roles(self):
        # Kurum A müdürü, öğretmeni, öğrencisi, velisi Kurum B projesine erişemez (404)
        for c in (
            self._login_adult("mudur_a", "MudurPass123!"),
            self._login_adult("ogretmen_a1", "TeachPass123!"),
            self._login_student("KODA5A", "student_a1", "1234"),
            self._login_adult("veli_a1", "ParentPass123!"),
        ):
            r = c.get("/api/projects/proj_b1_approved")
            self.assertEqual(r.status_code, 404)

        # Kurum A müdürü Kurum B kullanıcısını veya sınıfını göremez/silemez (404)
        admin_a = self._login_adult("mudur_a", "MudurPass123!")
        self.assertEqual(admin_a.delete("/api/school/users/student_b1").status_code, 404)
        self.assertEqual(admin_a.get("/api/classes/class_b1/inventory").status_code, 404)

    def test_teacher_cannot_see_unassigned_class_or_student_or_edit_project(self):
        teacher = self._login_adult("ogretmen_a1", "TeachPass123!")
        # Atandığı class_a1 öğrencisini ve projesini görür
        self.assertEqual(teacher.get("/api/teacher/classes/class_a1/students").status_code, 200)
        self.assertEqual(teacher.get("/api/projects/proj_a1_approved").status_code, 200)

        # Atanmadığı class_a2 öğrencisini veya projesini göremez -> 404
        self.assertEqual(teacher.get("/api/teacher/classes/class_a2/students").status_code, 404)
        self.assertEqual(teacher.get("/api/projects/proj_a2_draft").status_code, 404)
        self.assertEqual(teacher.post("/api/teacher/students/student_a2/reset-pin").status_code, 404)

        # Öğretmen öğrenci adına proje içeriği kaydedemez/değiştiremez -> 403
        proj_payload = json.loads(make_sample_project_json("Değiştirilmiş"))
        self.assertEqual(
            teacher.post("/api/projects", json={"id": "proj_a1_approved", "project": proj_payload}).status_code,
            403,
        )

    def test_student_cannot_read_or_delete_other_student_project(self):
        stu1 = self._login_student("KODA5A", "student_a1", "1234")
        # Kendi projesini okur
        self.assertEqual(stu1.get("/api/projects/proj_a1_approved").status_code, 200)
        # Aynı kurumdaki başka öğrencinin (student_a2) projesini okuyamaz / silemez -> 404
        self.assertEqual(stu1.get("/api/projects/proj_a2_draft").status_code, 404)
        self.assertEqual(stu1.delete("/api/projects/proj_a2_draft").status_code, 404)

    def test_parent_sees_only_own_child_shared_projects_and_cannot_mutate(self):
        parent = self._login_adult("veli_a1", "ParentPass123!")
        projs = parent.get("/api/projects")
        self.assertEqual(projs.status_code, 200)
        ids = [p["id"] for p in projs.json()]
        self.assertEqual(ids, ["proj_a1_approved"])

        # Başka çocuğun projesine 404
        self.assertEqual(parent.get("/api/projects/proj_a2_draft").status_code, 404)
        # Veli proje silemez / kaydedemez -> 403
        self.assertEqual(parent.delete("/api/projects/proj_a1_approved").status_code, 403)
        self.assertEqual(
            parent.post("/api/projects", json={"project": json.loads(make_sample_project_json())}).status_code,
            403,
        )

    def test_super_admin_cannot_access_projects_and_school_staff_cannot_edit_inst_settings(self):
        sadmin = self._login_adult("superadmin", "SuperPass123!")
        self.assertEqual(sadmin.get("/api/projects").status_code, 403)
        self.assertEqual(sadmin.get("/api/projects/proj_a1_approved").status_code, 403)
        # Ancak agregre istatistikleri ve kurum listesini görebilir
        self.assertEqual(sadmin.get("/api/super-admin/stats").status_code, 200)
        self.assertEqual(sadmin.get("/api/super-admin/institutions").status_code, 200)

        # school_staff kullanıcı listeleyebilir ancak kurum ayarlarını değiştiremez (403)
        staff = self._login_adult("muduryrd_a", "StaffPass123!")
        self.assertEqual(staff.get("/api/school/users").status_code, 200)
        self.assertEqual(staff.patch("/api/school/institution", json={"name": "Yeni Ad"}).status_code, 403)


if __name__ == "__main__":
    unittest.main()
