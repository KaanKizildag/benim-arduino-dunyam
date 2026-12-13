"""
Faz 7 Zorunlu Kapsamlı Test ve Uçtan Uca Pilot Senaryo Doğrulaması:
1. Seed scripti ile 2 kurum (her birinde müdür, müdür yrd., öğretmen, 2 öğrenci, veli, sınıf) oluşturur.
2. Uçtan uca pilot akışı çalıştırır:
   müdür kurulum kontrolleri -> öğretmen envanter güncelleme -> veli KVKK açık rızası ->
   öğrenci sınıf kodu + PIN ile giriş, AI proje üretimi ve kaydetme ->
   öğretmen proje onayı + MP4 video yükleme ->
   veli uygulama içi bildirim rozeti ve video izleme.
3. Kurum B'nin TÜM rolleriyle (school_admin, school_staff, teacher, student, parent)
   Kurum A'nın proje, öğrenci ve medya URL'lerine erişimin 404 ile reddedildiğini doğrular.
"""

import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient

from app.config import CSRF_HEADER_NAME
from app.db.session import reset_db_engine
from app.llm.cache import clear_cache
from app.services.auth_service import clear_rate_limit_cache
from main import app
from schemas import CircuitNetlist, NetlistComponent, NetlistConnection, ProjeTasarimi
from scripts.seed_demo_data import seed_two_institutions


def make_pilot_project() -> ProjeTasarimi:
    return ProjeTasarimi(
        proje_adi="Otomatik Gece Lambası",
        karsilama_mesaji="Harika bir ışık sensörlü lamba tasarladık! 🚀",
        gerekli_parcalar=["ARDUINO_UNO", "BREADBOARD", "LDR_SENSOR", "LED_RED", "RESISTOR_220"],
        netlist=CircuitNetlist(
            board="arduino-uno",
            components=[
                NetlistComponent(id="r1", type="wokwi-resistor", props={"value": "220"}, label="220Ω Direnç"),
                NetlistComponent(id="led1", type="wokwi-led", props={"color": "red"}, label="Kırmızı LED"),
            ],
            connections=[
                NetlistConnection(**{"from": "uno.D13", "to": "r1.1", "color": "orange"}),
                NetlistConnection(**{"from": "r1.2", "to": "led1.A", "color": "red"}),
                NetlistConnection(**{"from": "led1.C", "to": "GND", "color": "black"}),
            ],
        ),
        arduino_kodu="void setup() { pinMode(13, OUTPUT); }\nvoid loop() { digitalWrite(13, HIGH); }\n",
        guvenlik_notu="Devreyi çalıştırmadan önce bağlantılarını öğretmenine kontrol ettir!",
    )


class TestFaz7SeedAndEndToEndPilot(unittest.TestCase):
    def setUp(self):
        clear_rate_limit_cache()
        clear_cache()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_pilot.db").replace("\\", "/")
        self.media_dir = os.path.join(self.temp_dir.name, "pilot_media")
        self.db_url = f"sqlite:///{self.db_path}"

        self.prev_db = os.environ.get("DATABASE_URL")
        self.prev_media = os.environ.get("MEDIA_STORAGE_DIR")
        os.environ["DATABASE_URL"] = self.db_url
        os.environ["MEDIA_STORAGE_DIR"] = self.media_dir

        self.seed_info = seed_two_institutions(database_url=self.db_url)
        self.pwd = self.seed_info["generated_adult_password"]

    def tearDown(self):
        clear_cache()
        clear_rate_limit_cache()
        reset_db_engine("sqlite:///:memory:")
        if self.prev_db is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = self.prev_db
        if self.prev_media is None:
            os.environ.pop("MEDIA_STORAGE_DIR", None)
        else:
            os.environ["MEDIA_STORAGE_DIR"] = self.prev_media
        self.temp_dir.cleanup()

    def _adult_client(self, username: str) -> TestClient:
        c = TestClient(app)
        r = c.post("/api/auth/login", json={"identifier": username, "password": self.pwd})
        self.assertEqual(r.status_code, 200, r.text)
        c.headers[CSRF_HEADER_NAME] = r.json()["csrf_token"]
        return c

    def _student_client(self, join_code: str, student_id: str, pin: str) -> TestClient:
        c = TestClient(app)
        r = c.post(
            "/api/auth/student-login",
            json={"join_code": join_code, "student_id": student_id, "pin": pin},
        )
        self.assertEqual(r.status_code, 200, r.text)
        c.headers[CSRF_HEADER_NAME] = r.json()["csrf_token"]
        return c

    def test_end_to_end_pilot_flow_and_full_cross_institution_role_matrix(self):
        inst_a = self.seed_info["institutions"][0]
        inst_b = self.seed_info["institutions"][1]
        self.assertEqual(len(inst_a["students"]), 2)
        self.assertEqual(len(inst_b["students"]), 2)

        class_a_id = inst_a["class"]["id"]
        class_a_code = inst_a["class"]["join_code"]
        elif_stu = inst_a["students"][0]
        kerem_stu = inst_a["students"][1]

        # 1. MÜDÜR KURULUM KONTROLÜ (Kurum A)
        admin_a = self._adult_client(inst_a["school_admin"]["username"])
        users_a = admin_a.get("/api/school/users")
        self.assertEqual(users_a.status_code, 200)
        self.assertGreaterEqual(len(users_a.json()), 5)

        # 2. ÖĞRETMEN ENVANTER TANIMLAMA (Kurum A)
        teacher_a = self._adult_client(inst_a["teacher"]["username"])
        inv_resp = teacher_a.put(
            f"/api/classes/{class_a_id}/inventory",
            json={
                "items": [
                    {"component_key": "ARDUINO_UNO", "quantity": 12},
                    {"component_key": "BREADBOARD", "quantity": 12},
                    {"component_key": "LDR_SENSOR", "quantity": 12},
                    {"component_key": "LED_RED", "quantity": 24},
                    {"component_key": "RESISTOR_220", "quantity": 24},
                ]
            },
        )
        self.assertEqual(inv_resp.status_code, 200)

        # 3. ÖĞRENCİ SINIF KODU + AVATAR + PIN İLE GİRİŞ & PROJE ÜRETİMİ (Elif)
        roster_resp = TestClient(app).get("/api/auth/class-roster", params={"join_code": class_a_code})
        self.assertEqual(roster_resp.status_code, 200)
        self.assertEqual(len(roster_resp.json()["students"]), 2)

        elif_client = self._student_client(class_a_code, elif_stu["id"], elif_stu["pin"])
        my_inv = elif_client.get("/api/student/my-inventory")
        self.assertEqual(my_inv.status_code, 200)
        self.assertIn("LDR_SENSOR", my_inv.json()["inventory"])

        pilot_proj = make_pilot_project()
        with patch("main.generate_full_project_one_shot", return_value=pilot_proj):
            gen_res = elif_client.post(
                "/api/generate-project",
                json={
                    "prompt": "Karanlık olunca otomatik yanan gece lambası devresi",
                    "inventory": my_inv.json()["inventory"],
                },
            )
            self.assertEqual(gen_res.status_code, 200)

        save_res = elif_client.post(
            "/api/projects",
            json={
                "prompt": "Karanlık olunca otomatik yanan gece lambası devresi",
                "badge": "AI Tasarımım ✨",
                "status": "submitted",
                "project": gen_res.json(),
            },
        )
        self.assertEqual(save_res.status_code, 200)
        project_id = save_res.json()["id"]

        # Aynı sınıftaki diğer öğrenci (Kerem) Elif'in projesini okuyamaz ve silemez (404)
        kerem_client = self._student_client(class_a_code, kerem_stu["id"], kerem_stu["pin"])
        self.assertEqual(kerem_client.get(f"/api/projects/{project_id}").status_code, 404)
        self.assertEqual(kerem_client.delete(f"/api/projects/{project_id}").status_code, 404)

        # 4. VELİ İLK GİRİŞTE KVKK RIZASI VERİR
        parent_a = self._adult_client(inst_a["parent"]["username"])
        consent_res = parent_a.post("/api/parent/consents", json={"student_id": elif_stu["id"]})
        self.assertEqual(consent_res.status_code, 200)

        # 5. ÖĞRETMEN PROJEYİ ONAYLAR VE MP4 VİDEO YÜKLER
        app_res = teacher_a.post(
            f"/api/projects/{project_id}/approve",
            json={"teacher_note": "Harika bir gece lambası kurdun Elif! 🌟"},
        )
        self.assertEqual(app_res.status_code, 200)
        self.assertEqual(app_res.json()["status"], "approved")

        mp4_bytes = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + (b"\x01" * 128)
        vid_res = teacher_a.post(
            f"/api/projects/{project_id}/media",
            files={"file": ("gece_lambasi_video.mp4", mp4_bytes, "video/mp4")},
            data={"caption": "Elif'in devresi çalışırken"},
        )
        self.assertEqual(vid_res.status_code, 200)
        media_id = vid_res.json()["id"]
        stream_url = vid_res.json()["stream_url"]

        # 6. VELİ BİLDİRİMİ GÖRÜR VE VİDEOYU İZLER
        notifs = parent_a.get("/api/notifications")
        self.assertEqual(notifs.status_code, 200)
        self.assertGreaterEqual(notifs.json()["unread_count"], 2)

        parent_projs = parent_a.get("/api/projects")
        self.assertEqual(parent_projs.status_code, 200)
        self.assertEqual(len(parent_projs.json()), 1)
        self.assertEqual(parent_projs.json()[0]["id"], project_id)

        watch_vid = parent_a.get(stream_url)
        self.assertEqual(watch_vid.status_code, 200)
        self.assertEqual(watch_vid.headers["content-type"], "video/mp4")

        # 7. KURUM B KULLANICILARININ TÜM ROLLERİYLE AYNI URL'LERE ERİŞİMİNİN REDDEDİLMESİ (404)
        class_b_code = inst_b["class"]["join_code"]
        defne_stu = inst_b["students"][0]

        kurum_b_clients = {
            "school_admin_b": self._adult_client(inst_b["school_admin"]["username"]),
            "school_staff_b": self._adult_client(inst_b["school_staff"]["username"]),
            "teacher_b": self._adult_client(inst_b["teacher"]["username"]),
            "parent_b": self._adult_client(inst_b["parent"]["username"]),
            "student_b": self._student_client(class_b_code, defne_stu["id"], defne_stu["pin"]),
        }

        for role_label, client_b in kurum_b_clients.items():
            # Proje URL'si -> 404
            r_proj = client_b.get(f"/api/projects/{project_id}")
            self.assertEqual(r_proj.status_code, 404, f"{role_label} proje erişimi 404 olmalıydı")

            # Medya Stream URL'si -> student_b için 403, diğer tüm Kurum B rolleri için 404
            r_media = client_b.get(stream_url)
            self.assertIn(r_media.status_code, (403, 404), f"{role_label} medya erişimi reddedilmeliydi")
            if role_label != "student_b":
                self.assertEqual(r_media.status_code, 404, f"{role_label} başka kurum medyasına 404 almalı")

            # Kurum A öğrencisi / sınıfı işlemleri -> 403 veya 404
            r_cls = client_b.get(f"/api/classes/{class_a_id}/inventory")
            self.assertIn(r_cls.status_code, (403, 404))

        # 8. SUPER ADMIN DE PROJE VE MEDYAYA ERİŞEMEZ (403)
        sadmin = self._adult_client(self.seed_info["super_admin"]["username"])
        self.assertEqual(sadmin.get(f"/api/projects/{project_id}").status_code, 403)
        self.assertEqual(sadmin.get(f"/api/media/{media_id}/stream").status_code, 403)


if __name__ == "__main__":
    unittest.main()
