"""
Faz 4 Testleri:
- Öğrenci ve kurum bazlı günlük mesaj/proje kotaları (429 + Türkçe çocuk dostu mesaj)
- Cache isabeti (get_cached_project) kotayı DÜŞÜRMEZ
- Model ve API anahtarları sunucu tarafında tutulur; super_admin ayarlarından yönetilir
- Genişletilmiş prompt_filter (yüksek voltaj/yaşa uygun olmayan içerik, revise ve fix-code filtreleri)
- Sistem promptunda donanım güvenliği ve 'öğretmenine kontrol ettir' kuralı (token bütçesi korunarak)
"""

import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient

from app.auth.security import hash_secret
from app.config import CSRF_HEADER_NAME
from app.db.models import Classroom, ClassStudent, Institution, User
from app.db.session import get_session_local, init_db, reset_db_engine
from app.llm.cache import clear_cache, set_cached_project
from app.llm.catalog import build_one_shot_system_prompt
from app.services.auth_service import clear_rate_limit_cache
from main import app
from schemas import CircuitNetlist, NetlistComponent, NetlistConnection, ProjeTasarimi


def make_valid_cached_project_dict() -> dict:
    p = ProjeTasarimi(
        proje_adi="Önbellek Gece Lambası",
        karsilama_mesaji="Harika devre!",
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
        guvenlik_notu="Devreyi çalıştırmadan önce bağlantılarını öğretmenine kontrol ettir!",
    )
    return p.model_dump(by_alias=True)


class TestFaz4QuotasModelsAndGuardrails(unittest.TestCase):
    def setUp(self):
        clear_rate_limit_cache()
        clear_cache()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_faz4.db").replace("\\", "/")
        self.db_url = f"sqlite:///{self.db_path}"
        self.prev_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = self.db_url
        reset_db_engine(self.db_url)
        init_db()

        session_factory = get_session_local()
        with session_factory() as db:
            inst = Institution(
                id="inst_q",
                name="Kota Okulu",
                slug="kota-okulu",
                status="active",
                daily_message_limit=10,
                daily_project_limit=5,
                student_daily_message_limit=3,
                student_daily_project_limit=2,
            )
            super_admin = User(
                id="sadmin_q",
                institution_id=None,
                role="super_admin",
                username="sadmin_q",
                password_hash=hash_secret("SuperPass123!"),
                display_name="Super Admin",
            )
            student = User(
                id="stu_q1",
                institution_id="inst_q",
                role="student",
                display_name="Deniz",
                pin_hash=hash_secret("2468"),
            )
            cls = Classroom(id="cls_q1", institution_id="inst_q", name="5-Q", join_code="KOTA5Q")
            db.add_all([inst, super_admin, student, cls])
            db.flush()
            db.add(ClassStudent(institution_id="inst_q", class_id="cls_q1", student_id="stu_q1"))
            db.commit()

    def tearDown(self):
        clear_cache()
        clear_rate_limit_cache()
        reset_db_engine("sqlite:///:memory:")
        if self.prev_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = self.prev_db_url
        self.temp_dir.cleanup()

    def _login_super_admin(self) -> TestClient:
        c = TestClient(app)
        r = c.post("/api/auth/login", json={"identifier": "sadmin_q", "password": "SuperPass123!"})
        self.assertEqual(r.status_code, 200)
        c.headers[CSRF_HEADER_NAME] = r.json()["csrf_token"]
        return c

    def _login_student(self) -> TestClient:
        c = TestClient(app)
        r = c.post("/api/auth/student-login", json={"join_code": "KOTA5Q", "student_id": "stu_q1", "pin": "2468"})
        self.assertEqual(r.status_code, 200)
        c.headers[CSRF_HEADER_NAME] = r.json()["csrf_token"]
        return c

    def test_quota_exceeded_returns_429_turkish_message_and_cache_hit_does_not_consume_quota(self):
        sadmin = self._login_super_admin()
        # Aktif modeli sabit yapalım ki önbellek anahtarı birebir eşleşsin
        upd = sadmin.put(
            "/api/super-admin/settings",
            json={
                "default_model": "gemini/gemini-2.5-flash",
                "allowed_models": ["gemini/gemini-2.5-flash"],
                "provider_keys": {"gemini": "AIzaSyTestServerSideKey9876"},
            },
        )
        self.assertEqual(upd.status_code, 200)
        # Anahtar maskeli dönmeli, açık metin sızmamalı!
        self.assertNotIn("AIzaSyTestServerSideKey9876", upd.text)
        self.assertTrue(upd.json()["provider_keys_status"]["gemini"]["configured"])

        stu = self._login_student()

        # 1. Önbelleğe hazır bir proje koyalım ve 5 kez çağıralım -> kotadan HİÇ düşmemeli!
        cached_dict = make_valid_cached_project_dict()
        inv = ["ARDUINO_UNO", "BREADBOARD", "LED_RED", "RESISTOR_220"]
        prompt_cached = "Kırmızı led yakıp söndüren devre"
        set_cached_project(prompt_cached, inv, "gemini/gemini-2.5-flash", cached_dict)

        for _ in range(5):
            r_hit = stu.post("/api/generate-project", json={"prompt": prompt_cached, "inventory": inv})
            self.assertEqual(r_hit.status_code, 200)

        me_after_cache = stu.get("/api/auth/me").json()["user"]["quota"]
        self.assertEqual(me_after_cache["used_projects"], 0)
        self.assertEqual(me_after_cache["used_messages"], 0)

        # 2. Şimdi önbellekte OLMAYAN 2 yeni proje üretelim (student_daily_project_limit = 2)
        fake_proj = ProjeTasarimi(**cached_dict)
        with patch("main.generate_full_project_one_shot", return_value=fake_proj):
            r1 = stu.post("/api/generate-project", json={"prompt": "Mesafe ölçen park sensörü 1", "inventory": inv})
            self.assertEqual(r1.status_code, 200)
            r2 = stu.post("/api/generate-project", json={"prompt": "Sıcaklık ölçen ekran devresi 2", "inventory": inv})
            self.assertEqual(r2.status_code, 200)

            # 3. 3. yeni proje isteğinde 429 + çocuk dostu Türkçe mesaj dönmeli!
            r3 = stu.post("/api/generate-project", json={"prompt": "Butonla çalışan kapı zili 3", "inventory": inv})
            self.assertEqual(r3.status_code, 429)
            detail = r3.json()["detail"]
            self.assertIn("günlük proje hakkını", detail)

            # Kota doluyken bile önbellekteki proje kotadan düşmediği için hala çalışabilmeli!
            r_still_cached = stu.post("/api/generate-project", json={"prompt": prompt_cached, "inventory": inv})
            self.assertEqual(r_still_cached.status_code, 200)

    def test_guardrails_on_high_voltage_revise_and_fix_code_and_system_prompt_safety(self):
        stu = self._login_student()

        # 220V şebeke elektriği / tehlikeli bağlantı engellenmeli
        r_hv = stu.post(
            "/api/generate-project",
            json={"prompt": "Arduino kablolarını doğrudan 220V ev prizine takıp lamba yakalım", "inventory": []},
        )
        self.assertEqual(r_hv.status_code, 400)
        self.assertIn("Güvenlik", r_hv.json()["detail"])

        # Revize akışı da filtreden geçmeli
        proj_dict = make_valid_cached_project_dict()
        r_rev = stu.post(
            "/api/revise-stream",
            json={
                "current_project": proj_dict,
                "revision_prompt": "Bomba zamanlayıcısı ekle",
                "inventory": ["ARDUINO_UNO", "BREADBOARD"],
            },
        )
        self.assertEqual(r_rev.status_code, 400)

        # Fix-code akışı da filtreden geçmeli
        r_fix = stu.post(
            "/api/fix-code",
            json={
                "code": "void setup(){} void loop(){}",
                "error": "syntax error",
                "project_context": "insanlara elektroşok silahı devresi",
            },
        )
        self.assertEqual(r_fix.status_code, 400)

        # Sistem promptunda kısa devre yasağı ve "öğretmenine kontrol ettir" uyarısı bulunmalı ve token bütçesi (<3500 karakter) korunmalı
        sys_prompt = build_one_shot_system_prompt("Karanlıkta yanan LED gece lambası", ["LED_RED", "LDR_SENSOR"])
        self.assertIn("öğretmenine kontrol ettir", sys_prompt.lower())
        self.assertLess(len(sys_prompt), 3500)

    def test_super_admin_dynamic_model_fetch_and_no_ollama(self):
        sadmin = self._login_super_admin()

        # Ollama modeli seçmeye çalışmak reddedilmeli (400)
        bad = sadmin.put(
            "/api/super-admin/settings",
            json={"default_model": "ollama/qwen2.5-coder:1.5b"},
        )
        self.assertEqual(bad.status_code, 400)

        # Token girildiğinde yalnız o sağlayıcının modelleri dönmeli
        fake_models = [
            {
                "id": "gemini/gemini-2.5-flash",
                "name": "Gemini 2.5 Flash",
                "raw_name": "gemini-2.5-flash",
                "provider": "gemini",
                "category": "Google Gemini",
            }
        ]
        with patch(
            "ai_service.fetch_models_for_provider",
            side_effect=lambda provider, key, force_refresh=False: (fake_models, None) if (provider == "gemini" and key) else ([], None),
        ):
            fetched = sadmin.post(
                "/api/super-admin/fetch-models",
                json={"provider_keys": {"gemini": "AIzaSyLiveTokenTest1234"}},
            )
        self.assertEqual(fetched.status_code, 200, fetched.text)
        body = fetched.json()
        self.assertEqual(len(body["models"]), 1)
        self.assertEqual(body["models"][0]["id"], "gemini/gemini-2.5-flash")
        self.assertNotIn("ollama", fetched.text.lower())


if __name__ == "__main__":
    unittest.main()
