"""
Faz 8 Testleri: Bireysel (B2C) Kullanım ve Bağımsız Öğrenci–Veli Paylaşım Mimarisi.
- Alembic 0001 -> 0002 migrasyonu ve account_type / KVKK veritabanı kısıtları
- Hibrit kayıt & giriş (bağımsız öğrenci e-postasız kayıt/giriş + veli kaydı & çocuk profili açma)
- 8 haneli tek kullanımlık veli eşleştirme kodu (geçerli, tekrar kullanım reddi, süresi dolmuş reddi)
- Çift sınır RBAC izolasyonu (B2C <-> B2B ve B2C <-> B2C 404; super_admin içerik yasağı 403)
- Tam aile akışı (Velimle Paylaş -> bildirim -> tebrik notu -> KVKK rıza -> EXIF temizli medya -> rıza iptali 403 -> PIN sıfırlama)
- Kişisel malzeme çantası kalıcılığı ve bireysel günlük kota denetimi (cache isabeti kotadan düşmez)
"""

from datetime import timedelta
import io
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from app.auth.security import hash_secret
from app.config import CSRF_HEADER_NAME
from app.db.models import (
    Classroom,
    ClassStudent,
    Institution,
    ParentPairingCode,
    Project,
    User,
    utcnow,
)
from app.db.session import get_engine, get_session_local, init_db, reset_db_engine
from app.llm.cache import clear_cache, set_cached_project
from app.services.auth_service import clear_rate_limit_cache
from main import app
from schemas import CircuitNetlist, NetlistComponent, NetlistConnection, ProjeTasarimi


def make_sample_project_payload(title: str = "Evde Gece Lambam") -> dict:
    p = ProjeTasarimi(
        proje_adi=title,
        karsilama_mesaji="Harika bir bireysel proje!",
        gerekli_parcalar=["ARDUINO_UNO", "BREADBOARD", "LED_RED", "RESISTOR_220"],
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
    )
    return p.model_dump(by_alias=True)


def create_jpeg_with_exif_bytes() -> bytes:
    img = Image.new("RGB", (32, 32), color=(40, 180, 255))
    exif = img.getexif()
    exif[0x010E] = "Ev Adresi ve Gizli Konum"
    exif[0x010F] = "EvTelefonu"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


class TestFaz8IndividualB2CArchitecture(unittest.TestCase):
    def setUp(self):
        clear_rate_limit_cache()
        clear_cache()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_faz8.db").replace("\\", "/")
        self.media_dir = os.path.join(self.temp_dir.name, "media_vault_faz8")
        self.db_url = f"sqlite:///{self.db_path}"

        self.prev_db = os.environ.get("DATABASE_URL")
        self.prev_media = os.environ.get("MEDIA_STORAGE_DIR")
        os.environ["DATABASE_URL"] = self.db_url
        os.environ["MEDIA_STORAGE_DIR"] = self.media_dir
        reset_db_engine(self.db_url)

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

    def _run_alembic_upgrade(self):
        backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        alembic_cfg = Config(os.path.join(backend_dir, "alembic.ini"))
        alembic_cfg.set_main_option("script_location", os.path.join(backend_dir, "alembic"))
        alembic_cfg.set_main_option("sqlalchemy.url", self.db_url)
        command.upgrade(alembic_cfg, "head")

    def test_alembic_0002_migration_and_account_type_constraints(self):
        self._run_alembic_upgrade()
        inspector = inspect(get_engine())
        tables = set(inspector.get_table_names())
        self.assertIn("parent_pairing_codes", tables)
        self.assertIn("user_inventories", tables)

        with get_session_local()() as db:
            # 1. Bireysel öğrenci (e-postasız, institution_id=None) -> kabul
            ind_stu = User(
                institution_id=None,
                account_type="individual",
                role="student",
                username="ali_bireysel",
                email=None,
                display_name="Ali",
                pin_hash=hash_secret("1234"),
            )
            db.add(ind_stu)
            db.commit()

            # 2. Bireysel öğrenciye e-posta girilmesi -> KVKK kısıtı engellemeli
            with self.assertRaises(IntegrityError):
                db.add(
                    User(
                        institution_id=None,
                        account_type="individual",
                        role="student",
                        username="ali_email",
                        email="ali@ev.com",
                        display_name="Ali E-posta",
                    )
                )
                db.commit()
            db.rollback()

            # 3. Kurumsal rol (teacher) kurumsuz eklenememeli
            with self.assertRaises(IntegrityError):
                db.add(
                    User(
                        institution_id=None,
                        account_type="individual",
                        role="teacher",
                        username="ogretmen_bireysel",
                        display_name="Hatalı Öğretmen",
                    )
                )
                db.commit()
            db.rollback()

            # 4. account_type='institutional' öğrenci institution_id=None ile eklenememeli
            with self.assertRaises(IntegrityError):
                db.add(
                    User(
                        institution_id=None,
                        account_type="institutional",
                        role="student",
                        username="kurumsal_yetim",
                        display_name="Yetim Kurumsal",
                    )
                )
                db.commit()
            db.rollback()

    def test_hybrid_onboarding_pairing_isolation_family_flow_media_and_quotas(self):
        init_db()

        # Bir kurumsal okul + okul müdürü + okul öğrencisi + super_admin hazırlayalım (sınır izolasyon testi için)
        with get_session_local()() as db:
            inst = Institution(id="inst_school", name="Pilot Okul", slug="pilot-okul", status="active")
            db.add(inst)
            db.flush()
            sadmin = User(
                id="sadmin_b2c",
                institution_id=None,
                account_type="institutional",
                role="super_admin",
                username="sadmin_b2c",
                password_hash=hash_secret("SuperPass123!"),
                display_name="Super Admin",
            )
            school_admin = User(
                id="school_adm_1",
                institution_id="inst_school",
                account_type="institutional",
                role="school_admin",
                username="mudur_pilot",
                password_hash=hash_secret("MudurPass123!"),
                display_name="Okul Müdürü",
            )
            school_stu = User(
                id="school_stu_1",
                institution_id="inst_school",
                account_type="institutional",
                role="student",
                display_name="Okul Öğrencisi",
                pin_hash=hash_secret("1111"),
            )
            cls = Classroom(id="cls_pilot", institution_id="inst_school", name="6-A", join_code="PLT6AA")
            db.add_all([sadmin, school_admin, school_stu, cls])
            db.flush()
            db.add(ClassStudent(institution_id="inst_school", class_id="cls_pilot", student_id="school_stu_1"))
            db.add(
                Project(
                    id="proj_school_1",
                    institution_id="inst_school",
                    owner_student_id="school_stu_1",
                    class_id="cls_pilot",
                    title="Okul Projesi",
                    prompt="LED yak",
                    status="submitted",
                    project_json=json.dumps(make_sample_project_payload("Okul Projesi"), ensure_ascii=False),
                )
            )
            db.commit()

        # 1. Bağımsız öğrenci kayıt olur (e-postasız)
        stu1 = TestClient(app)
        reg_s1 = stu1.post(
            "/api/auth/register-student",
            json={"display_name": "Efe", "username": "efe_mucit", "pin": "2580", "avatar": "🦊"},
        )
        self.assertEqual(reg_s1.status_code, 200, reg_s1.text)
        stu1.headers[CSRF_HEADER_NAME] = reg_s1.json()["csrf_token"]
        stu1_id = reg_s1.json()["user"]["id"]
        self.assertEqual(reg_s1.json()["user"]["account_type"], "individual")
        self.assertIsNone(reg_s1.json()["user"]["institution_id"])
        self.assertIsNone(reg_s1.json()["user"]["email"])

        # İkinci bağımsız öğrenci (izolasyon testi için)
        stu2 = TestClient(app)
        reg_s2 = stu2.post(
            "/api/auth/register-student",
            json={"display_name": "Defne", "username": "defne_mucit", "pin": "3690"},
        )
        self.assertEqual(reg_s2.status_code, 200, reg_s2.text)
        stu2.headers[CSRF_HEADER_NAME] = reg_s2.json()["csrf_token"]

        # Bireysel öğrenci kendi kişisel malzeme çantasını kaydedip okuyabilir
        inv_save = stu1.put(
            "/api/student/my-inventory",
            json={"inventory": ["LED_GREEN", "SERVO_MOTOR", "ULTRASONIC_SENSOR"]},
        )
        self.assertEqual(inv_save.status_code, 200, inv_save.text)
        inv_get = stu1.get("/api/student/my-inventory")
        self.assertEqual(inv_get.status_code, 200)
        self.assertIn("SERVO_MOTOR", inv_get.json()["inventory"])
        self.assertIn("ARDUINO_UNO", inv_get.json()["inventory"])

        # 2. Bağımsız öğrenci 8 haneli veli eşleştirme kodu üretir
        code_res = stu1.post("/api/student/pairing-code")
        self.assertEqual(code_res.status_code, 200, code_res.text)
        pairing_code = code_res.json()["formatted_code"]
        self.assertIn("-", pairing_code)

        # 3. Bireysel veli kayıt olur ve eşleştirme koduyla Efe'ye bağlanır
        parent1 = TestClient(app)
        reg_p1 = parent1.post(
            "/api/auth/register-parent",
            json={
                "display_name": "Zeynep Veli",
                "email": "zeynep@aile.com",
                "password": "ParentSecret123!",
            },
        )
        self.assertEqual(reg_p1.status_code, 200, reg_p1.text)
        parent1.headers[CSRF_HEADER_NAME] = reg_p1.json()["csrf_token"]
        self.assertEqual(reg_p1.json()["user"]["account_type"], "individual")
        self.assertIsNone(reg_p1.json()["user"]["institution_id"])

        link_res = parent1.post(
            "/api/parent/link-student",
            json={"pairing_code": pairing_code, "relation_label": "Anne"},
        )
        self.assertEqual(link_res.status_code, 200, link_res.text)
        self.assertEqual(link_res.json()["student_id"], stu1_id)

        # Aynı kod ikinci kez kullanılamaz!
        parent2 = TestClient(app)
        reg_p2 = parent2.post(
            "/api/auth/register-parent",
            json={
                "display_name": "Başka Veli",
                "email": "baska@aile.com",
                "password": "ParentSecret123!",
            },
        )
        parent2.headers[CSRF_HEADER_NAME] = reg_p2.json()["csrf_token"]
        reuse_res = parent2.post("/api/parent/link-student", json={"pairing_code": pairing_code})
        self.assertEqual(reuse_res.status_code, 400)

        # Süresi dolmuş kod reddedilir
        code2 = stu2.post("/api/student/pairing-code").json()["code"]
        with get_session_local()() as db:
            row = db.execute(select(ParentPairingCode).where(ParentPairingCode.code == code2)).scalar_one()
            row.expires_at = utcnow() - timedelta(minutes=5)
            db.commit()
        expired_res = parent2.post("/api/parent/link-student", json={"pairing_code": code2})
        self.assertEqual(expired_res.status_code, 400)

        # 4. Veli panelinden yeni çocuk profili oluşturma (hibrit yön 2) + çocuğun girişi
        created_child = parent1.post(
            "/api/parent/children",
            json={
                "display_name": "Kaan",
                "username": "kaan_ev",
                "pin": "4321",
                "avatar": "🚀",
                "relation_label": "Anne",
            },
        )
        self.assertEqual(created_child.status_code, 200, created_child.text)
        kaan_login = TestClient(app)
        kl_res = kaan_login.post(
            "/api/auth/student-individual-login",
            json={"username": "kaan_ev", "pin": "4321"},
        )
        self.assertEqual(kl_res.status_code, 200, kl_res.text)

        # 5. Bireysel öğrenci proje kaydedip "Velimle Paylaş" (/submit) yapar
        save_p = stu1.post(
            "/api/projects",
            json={"prompt": "Karanlıkta yanan gece lambam", "project": make_sample_project_payload("Efe Gece Lambası")},
        )
        self.assertEqual(save_p.status_code, 200, save_p.text)
        efe_proj_id = save_p.json()["id"]

        # Taslak proje henüz veli listesinde görünmez; submit sonrası görünür ve veliye bildirim gider
        self.assertEqual(len(parent1.get("/api/projects").json()), 0)
        sub_res = stu1.post(f"/api/projects/{efe_proj_id}/submit")
        self.assertEqual(sub_res.status_code, 200, sub_res.text)

        parent_projs = parent1.get("/api/projects").json()
        self.assertEqual(len(parent_projs), 1)
        self.assertEqual(parent_projs[0]["id"], efe_proj_id)

        parent_notifs = parent1.get("/api/notifications").json()
        self.assertGreaterEqual(parent_notifs["unread_count"], 1)

        # 6. Çift sınır izolasyon testleri (B2C <-> B2C, B2C <-> B2B, super_admin)
        # Diğer bireysel öğrenci Efe'nin projesini göremez -> 404
        self.assertEqual(stu2.get(f"/api/projects/{efe_proj_id}").status_code, 404)
        # Bireysel öğrenci okul projesini göremez -> 404
        self.assertEqual(stu1.get("/api/projects/proj_school_1").status_code, 404)
        # Eşleşmemiş bireysel veli Efe'nin projesini göremez -> 404
        self.assertEqual(parent2.get(f"/api/projects/{efe_proj_id}").status_code, 404)
        # Okul müdürü bireysel projeyi göremez -> 404
        school_adm = TestClient(app)
        sa_login = school_adm.post("/api/auth/login", json={"identifier": "mudur_pilot", "password": "MudurPass123!"})
        school_adm.headers[CSRF_HEADER_NAME] = sa_login.json()["csrf_token"]
        self.assertEqual(school_adm.get(f"/api/projects/{efe_proj_id}").status_code, 404)
        # Bireysel öğrenci kurumsal okul endpoint'ine erişemez -> 403
        self.assertEqual(stu1.get("/api/school/users").status_code, 403)
        # super_admin bireysel projeye erişemez -> 403
        sadmin_client = TestClient(app)
        s_log = sadmin_client.post("/api/auth/login", json={"identifier": "sadmin_b2c", "password": "SuperPass123!"})
        sadmin_client.headers[CSRF_HEADER_NAME] = s_log.json()["csrf_token"]
        self.assertEqual(sadmin_client.get(f"/api/projects/{efe_proj_id}").status_code, 403)

        # 7. Veli tebrik notu yazar -> öğrenciye bildirim gider
        fb_res = parent1.post(
            f"/api/parent/projects/{efe_proj_id}/feedback",
            json={"parent_note": "Harikasın Efe, devren süper çalışıyor! 🌟"},
        )
        self.assertEqual(fb_res.status_code, 200, fb_res.text)
        self.assertEqual(fb_res.json()["parent_note"], "Harikasın Efe, devren süper çalışıyor! 🌟")
        stu1_notifs = stu1.get("/api/notifications").json()
        self.assertTrue(any(n["notification_type"] == "parent_feedback" for n in stu1_notifs["items"]))

        # 8. KVKK Medya Döngüsü: Rıza yokken 403 -> rıza onayı -> EXIF temizli yükleme & stream -> rıza iptali 403
        jpg_bytes = create_jpeg_with_exif_bytes()
        no_consent = stu1.post(
            f"/api/projects/{efe_proj_id}/media",
            files={"file": ("devre.jpg", jpg_bytes, "image/jpeg")},
            data={"caption": "İlk fotoğraf"},
        )
        self.assertEqual(no_consent.status_code, 403)

        grant_res = parent1.post("/api/parent/consents", json={"student_id": stu1_id})
        self.assertEqual(grant_res.status_code, 200, grant_res.text)

        up_res = stu1.post(
            f"/api/projects/{efe_proj_id}/media",
            files={"file": ("devre.jpg", jpg_bytes, "image/jpeg")},
            data={"caption": "Evde kurdum!"},
        )
        self.assertEqual(up_res.status_code, 200, up_res.text)
        media_id = up_res.json()["id"]

        # EXIF temizliği ve yetkili stream kontrolü (öğrenci ve veli erişir; diğerleri 404/403)
        stream_p1 = parent1.get(f"/api/media/{media_id}/stream")
        self.assertEqual(stream_p1.status_code, 200)
        with Image.open(io.BytesIO(stream_p1.content)) as cleaned:
            self.assertEqual(len(cleaned.getexif()), 0)
        self.assertEqual(stu1.get(f"/api/media/{media_id}/stream").status_code, 200)
        self.assertEqual(stu2.get(f"/api/media/{media_id}/stream").status_code, 404)
        self.assertEqual(parent2.get(f"/api/media/{media_id}/stream").status_code, 404)
        self.assertEqual(sadmin_client.get(f"/api/media/{media_id}/stream").status_code, 403)

        # Veli rızayı geri çekince medya stream anında 403 olmalı!
        rev_res = parent1.post(f"/api/parent/consents/{stu1_id}/revoke")
        self.assertEqual(rev_res.status_code, 200)
        self.assertEqual(parent1.get(f"/api/media/{media_id}/stream").status_code, 403)
        self.assertEqual(stu1.get(f"/api/media/{media_id}/stream").status_code, 403)

        # 9. Veli çocuğun PIN'ini sıfırlar -> eski oturum düşer, yeni PIN ile girilir
        reset_res = parent1.post(f"/api/parent/children/{stu1_id}/reset-pin", json={"new_pin": "9999"})
        self.assertEqual(reset_res.status_code, 200, reset_res.text)
        self.assertEqual(reset_res.json()["new_pin"], "9999")
        self.assertEqual(stu1.get("/api/auth/me").status_code, 401)

        stu1_relogin = TestClient(app)
        rl_res = stu1_relogin.post(
            "/api/auth/student-individual-login",
            json={"username": "efe_mucit", "pin": "9999"},
        )
        self.assertEqual(rl_res.status_code, 200, rl_res.text)
        stu1_relogin.headers[CSRF_HEADER_NAME] = rl_res.json()["csrf_token"]

        # 10. Bireysel günlük kota denetimi + cache hit kotadan düşmez + Super Admin agregre B2C istatistikleri
        sadmin_client.put(
            "/api/super-admin/settings",
            json={
                "default_model": "gemini/gemini-2.5-flash",
                "allowed_models": ["gemini/gemini-2.5-flash"],
                "quotas": {
                    "individual_daily_project_limit": 1,
                    "individual_daily_message_limit": 2,
                },
            },
        )
        sample_proj = make_sample_project_payload("Önbellek Devresi")
        inv_list = ["ARDUINO_UNO", "BREADBOARD", "LED_RED", "RESISTOR_220"]
        set_cached_project("Önbellekten kırmızı led", inv_list, "gemini/gemini-2.5-flash", sample_proj)
        # Cache hit kotayı tüketmez
        for _ in range(3):
            c_hit = stu1_relogin.post("/api/generate-project", json={"prompt": "Önbellekten kırmızı led", "inventory": inv_list})
            self.assertEqual(c_hit.status_code, 200)
        self.assertEqual(stu1_relogin.get("/api/auth/me").json()["user"]["quota"]["used_projects"], 0)

        # 1 gerçek üretim başarılı, 2.'si 429 döner
        with patch("main.generate_full_project_one_shot", return_value=ProjeTasarimi(**sample_proj)):
            g1 = stu1_relogin.post("/api/generate-project", json={"prompt": "Buzzer ile kapı zili", "inventory": inv_list})
            self.assertEqual(g1.status_code, 200)
            g2 = stu1_relogin.post("/api/generate-project", json={"prompt": "Servo motor kapı kolu", "inventory": inv_list})
            self.assertEqual(g2.status_code, 429)

        # Super Admin agregre B2C istatistikleri (kişisel veri olmadan)
        stats = sadmin_client.get("/api/super-admin/stats").json()
        self.assertEqual(stats["individual_students_count"], 3)  # efe, defne, kaan
        self.assertEqual(stats["individual_parents_count"], 2)  # parent1, parent2
        self.assertEqual(stats["individual_projects_count"], 1)  # efe's project
        self.assertEqual(stats["individual_usage"]["total_projects_generated"], 1)


if __name__ == "__main__":
    unittest.main()
