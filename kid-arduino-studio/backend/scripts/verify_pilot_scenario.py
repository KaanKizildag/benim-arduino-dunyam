"""
Canlı Uçtan Uca Pilot Senaryo Doğrulama Betiği:
Seed verisiyle 2 kurumu oluşturur ve FastAPI uygulaması üzerinde gerçek HTTP + Cookie + CSRF
oturumlarıyla şu senaryoyu adım adım çalıştırıp çıktısını raporlar:
1. Müdür kurulum ve sınıf/eşleştirme doğrulaması (Kurum A)
2. Öğretmen sınıf envanteri tanımlama
3. Öğrenci sınıf kodu + avatar + PIN ile giriş ve AI proje üretimi/kaydı
4. Veli KVKK açık rızası verme -> Öğretmen proje onayı + MP4 video yükleme
5. Veli uygulama içi bildirim rozeti kontrolü ve videoyu izleme (HTTP 200)
6. Kurum B kullanıcılarıyla (müdür, öğretmen, öğrenci, veli) aynı kaynak URL'lerine
   erişimin reddedildiğinin (HTTP 404 / 403) kanıtlanması.
"""

import os
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from app.config import CSRF_HEADER_NAME
from app.db.session import reset_db_engine
from main import app
from schemas import CircuitNetlist, NetlistComponent, NetlistConnection, ProjeTasarimi
from scripts.seed_demo_data import seed_two_institutions


def run_pilot_walkthrough() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db_url = f"sqlite:///{os.path.join(tmp, 'pilot_live.db').replace(os.sep, '/')}"
        media_dir = os.path.join(tmp, "media_vault")
        os.environ["DATABASE_URL"] = db_url
        os.environ["MEDIA_STORAGE_DIR"] = media_dir

        seed = seed_two_institutions(database_url=db_url)
        pwd = seed["generated_adult_password"]
        inst_a = seed["institutions"][0]
        inst_b = seed["institutions"][1]

        print("=== 1. SEED VERİSİ OLUŞTURULDU ===")
        print(f"Kurum A: {inst_a['name']} (Sınıf: {inst_a['class']['name']}, Kod: {inst_a['class']['join_code']})")
        print(f"Kurum B: {inst_b['name']} (Sınıf: {inst_b['class']['name']}, Kod: {inst_b['class']['join_code']})")

        # Adım 1: Müdür girişi ve kurulum kontrolü
        mudur_a = TestClient(app)
        r = mudur_a.post("/api/auth/login", json={"identifier": inst_a["school_admin"]["username"], "password": pwd})
        mudur_a.headers[CSRF_HEADER_NAME] = r.json()["csrf_token"]
        users_a = mudur_a.get("/api/school/users")
        print(f"[Müdür Kurulum] GET /api/school/users -> HTTP {users_a.status_code} ({len(users_a.json())} kullanıcı)")

        # Adım 2: Öğretmen girişi ve envanter tanımlama
        ogretmen_a = TestClient(app)
        r = ogretmen_a.post("/api/auth/login", json={"identifier": inst_a["teacher"]["username"], "password": pwd})
        ogretmen_a.headers[CSRF_HEADER_NAME] = r.json()["csrf_token"]
        class_a_id = inst_a["class"]["id"]
        r_inv = ogretmen_a.put(
            f"/api/classes/{class_a_id}/inventory",
            json={
                "items": [
                    {"component_key": "ARDUINO_UNO", "quantity": 10},
                    {"component_key": "BREADBOARD", "quantity": 10},
                    {"component_key": "LDR_SENSOR", "quantity": 10},
                    {"component_key": "LED_RED", "quantity": 20},
                    {"component_key": "RESISTOR_220", "quantity": 20},
                ]
            },
        )
        print(f"[Öğretmen Envanter] PUT /api/classes/{class_a_id}/inventory -> HTTP {r_inv.status_code} ({len(r_inv.json()['items'])} parça)")

        # Adım 3: Öğrenci PIN ile giriş ve proje üretimi
        elif_stu = inst_a["students"][0]
        ogrenci_a = TestClient(app)
        r = ogrenci_a.post(
            "/api/auth/student-login",
            json={
                "join_code": inst_a["class"]["join_code"],
                "student_id": elif_stu["id"],
                "pin": elif_stu["pin"],
            },
        )
        ogrenci_a.headers[CSRF_HEADER_NAME] = r.json()["csrf_token"]
        print(f"[Öğrenci Giriş] POST /api/auth/student-login ({elif_stu['display_name']}) -> HTTP {r.status_code}")

        sample_proj = ProjeTasarimi(
            proje_adi="Akıllı Gece Lambası",
            karsilama_mesaji="Harika!",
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
            arduino_kodu="void setup(){ pinMode(13, OUTPUT); }\nvoid loop(){ digitalWrite(13, HIGH); }\n",
            guvenlik_notu="Devreyi çalıştırmadan önce bağlantılarını öğretmenine kontrol ettir!",
        )
        with patch("main.generate_full_project_one_shot", return_value=sample_proj):
            r_gen = ogrenci_a.post(
                "/api/generate-project",
                json={"prompt": "Odam kararınca gece lambam yansın", "inventory": ["LDR_SENSOR", "LED_RED"]},
            )
        r_save = ogrenci_a.post(
            "/api/projects",
            json={"prompt": "Odam kararınca gece lambam yansın", "status": "submitted", "project": r_gen.json()},
        )
        project_id = r_save.json()["id"]
        project_url = f"/api/projects/{project_id}"
        print(f"[Öğrenci Proje] POST /api/projects -> HTTP {r_save.status_code}, URL: {project_url}")

        # Adım 4: Veli KVKK açık rızası + Öğretmen proje onayı ve video yükleme
        veli_a = TestClient(app)
        r = veli_a.post("/api/auth/login", json={"identifier": inst_a["parent"]["username"], "password": pwd})
        veli_a.headers[CSRF_HEADER_NAME] = r.json()["csrf_token"]
        r_cons = veli_a.post("/api/parent/consents", json={"student_id": elif_stu["id"]})
        print(f"[Veli KVKK Rıza] POST /api/parent/consents -> HTTP {r_cons.status_code} (is_active={r_cons.json()['is_active']})")

        r_app = ogretmen_a.post(f"{project_url}/approve", json={"teacher_note": "Çok başarılı devre Elif!"})
        mp4_data = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + (b"\x01" * 96)
        r_vid = ogretmen_a.post(
            f"{project_url}/media",
            files={"file": ("elif_gece_lambasi.mp4", mp4_data, "video/mp4")},
            data={"caption": "Gece lambası çalışıyor"},
        )
        media_url = r_vid.json()["stream_url"]
        print(f"[Öğretmen Onay & Video] POST {project_url}/approve -> HTTP {r_app.status_code}, POST {project_url}/media -> HTTP {r_vid.status_code}, Stream: {media_url}")

        # Adım 5: Veli bildirimi ve video izleme
        r_notif = veli_a.get("/api/notifications")
        r_watch = veli_a.get(media_url)
        print(f"[Veli Bildirim & İzleme] GET /api/notifications -> okunmamış={r_notif.json()['unread_count']}, GET {media_url} -> HTTP {r_watch.status_code} ({len(r_watch.content)} bayt)")

        # Adım 6: Kurum B kullanıcılarıyla aynı kaynak URL'lerine erişim denemesi (REDDEDİLMELİ!)
        print("=== 2. KURUM B İZOLASYON DOĞRULAMASI (AYNI URL'LERE ERİŞİM REDDİ) ===")
        for label, uname in [
            ("Kurum B Müdürü", inst_b["school_admin"]["username"]),
            ("Kurum B Öğretmeni", inst_b["teacher"]["username"]),
            ("Kurum B Velisi", inst_b["parent"]["username"]),
        ]:
            cb = TestClient(app)
            rb = cb.post("/api/auth/login", json={"identifier": uname, "password": pwd})
            cb.headers[CSRF_HEADER_NAME] = rb.json()["csrf_token"]
            p_try = cb.get(project_url)
            m_try = cb.get(media_url)
            print(f"[{label}] GET {project_url} -> HTTP {p_try.status_code} | GET {media_url} -> HTTP {m_try.status_code}")

        stu_b = inst_b["students"][0]
        cb_stu = TestClient(app)
        rb_s = cb_stu.post(
            "/api/auth/student-login",
            json={"join_code": inst_b["class"]["join_code"], "student_id": stu_b["id"], "pin": stu_b["pin"]},
        )
        cb_stu.headers[CSRF_HEADER_NAME] = rb_s.json()["csrf_token"]
        print(f"[Kurum B Öğrencisi] GET {project_url} -> HTTP {cb_stu.get(project_url).status_code} | GET {media_url} -> HTTP {cb_stu.get(media_url).status_code}")

        reset_db_engine("sqlite:///:memory:")


if __name__ == "__main__":
    run_pilot_walkthrough()
