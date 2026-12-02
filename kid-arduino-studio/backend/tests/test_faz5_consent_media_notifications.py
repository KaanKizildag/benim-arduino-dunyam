"""
Faz 5 Testleri:
- KVKK veli rızası yoksa medya yükleme 403
- Rıza verildiğinde medya yükleme (JPG EXIF temizliği + MP4 magic byte doğrulaması) başarılı
- Medya yüklendiğinde ve proje onaylandığında veliye uygulama içi bildirim gider
- Veli rızayı geri çektiğinde mevcut medya erişimi anında kapanır (403)
- super_admin, student, başka kurum kullanıcısı veya atanmamış öğretmen medyaya erişemez (403 / 404)
"""

import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from PIL import Image

from app.auth.security import hash_secret
from app.config import CSRF_HEADER_NAME
from app.db.models import Classroom, ClassStudent, ClassTeacher, Institution, ParentStudent, Project, User
from app.db.session import get_session_local, init_db, reset_db_engine
from app.services.auth_service import clear_rate_limit_cache
from main import app


def create_jpeg_with_exif_bytes() -> bytes:
    img = Image.new("RGB", (32, 32), color=(255, 80, 40))
    exif = img.getexif()
    # 0x010E = ImageDescription, 0x010F = Make
    exif[0x010E] = "Gizli Konum ve Kamera Bilgisi"
    exif[0x010F] = "TestPhoneKamera"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def create_valid_mp4_bytes() -> bytes:
    # Minimal ISO BMFF ftyp header
    return b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + (b"\x00" * 64)


class TestFaz5ConsentMediaAndNotifications(unittest.TestCase):
    def setUp(self):
        clear_rate_limit_cache()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_faz5.db").replace("\\", "/")
        self.media_dir = os.path.join(self.temp_dir.name, "media_vault")
        self.db_url = f"sqlite:///{self.db_path}"

        self.prev_db = os.environ.get("DATABASE_URL")
        self.prev_media = os.environ.get("MEDIA_STORAGE_DIR")
        os.environ["DATABASE_URL"] = self.db_url
        os.environ["MEDIA_STORAGE_DIR"] = self.media_dir
        reset_db_engine(self.db_url)
        init_db()

        sample_proj_json = json.dumps(
            {
                "proje_adi": "Akıllı Radar",
                "karsilama_mesaji": "Harika!",
                "gerekli_parcalar": ["ARDUINO_UNO", "BREADBOARD"],
                "netlist": {
                    "board": "arduino-uno",
                    "components": [{"id": "led1", "type": "wokwi-led", "props": {"color": "red"}, "label": "LED"}],
                    "connections": [{"from": "uno.D13", "to": "led1.A", "color": "red"}],
                },
                "arduino_kodu": "void setup(){} void loop(){}",
            },
            ensure_ascii=False,
        )

        session_factory = get_session_local()
        with session_factory() as db:
            inst_a = Institution(id="inst_a", name="Kurum A", slug="kurum-a", status="active")
            inst_b = Institution(id="inst_b", name="Kurum B", slug="kurum-b", status="active")
            db.add_all([inst_a, inst_b])
            db.flush()

            users = [
                User(id="sadmin", institution_id=None, role="super_admin", username="sadmin", password_hash=hash_secret("Pass12345!"), display_name="Super"),
                User(id="admin_a", institution_id="inst_a", role="school_admin", username="admin_a", password_hash=hash_secret("Pass12345!"), display_name="Müdür A"),
                User(id="teacher_a", institution_id="inst_a", role="teacher", username="teacher_a", password_hash=hash_secret("Pass12345!"), display_name="Öğretmen A"),
                User(id="teacher_other", institution_id="inst_a", role="teacher", username="teacher_other", password_hash=hash_secret("Pass12345!"), display_name="Diğer Öğretmen"),
                User(id="stu_a", institution_id="inst_a", role="student", display_name="Mert", pin_hash=hash_secret("1357")),
                User(id="parent_a", institution_id="inst_a", role="parent", username="parent_a", password_hash=hash_secret("Pass12345!"), display_name="Veli A"),
                User(id="admin_b", institution_id="inst_b", role="school_admin", username="admin_b", password_hash=hash_secret("Pass12345!"), display_name="Müdür B"),
            ]
            db.add_all(users)
            db.flush()

            cls_a = Classroom(id="cls_a", institution_id="inst_a", name="5-A", join_code="MED5AA")
            db.add(cls_a)
            db.flush()

            db.add(ClassTeacher(institution_id="inst_a", class_id="cls_a", teacher_id="teacher_a"))
            db.add(ClassStudent(institution_id="inst_a", class_id="cls_a", student_id="stu_a"))
            db.add(ParentStudent(institution_id="inst_a", parent_id="parent_a", student_id="stu_a"))

            db.add(
                Project(
                    id="proj_mert",
                    institution_id="inst_a",
                    owner_student_id="stu_a",
                    class_id="cls_a",
                    title="Akıllı Radar",
                    prompt="Radar",
                    status="submitted",
                    project_json=sample_proj_json,
                )
            )
            db.commit()

    def tearDown(self):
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

    def _login(self, username: str) -> TestClient:
        c = TestClient(app)
        r = c.post("/api/auth/login", json={"identifier": username, "password": "Pass12345!"})
        self.assertEqual(r.status_code, 200)
        c.headers[CSRF_HEADER_NAME] = r.json()["csrf_token"]
        return c

    def _login_student(self) -> TestClient:
        c = TestClient(app)
        r = c.post("/api/auth/student-login", json={"join_code": "MED5AA", "student_id": "stu_a", "pin": "1357"})
        self.assertEqual(r.status_code, 200)
        c.headers[CSRF_HEADER_NAME] = r.json()["csrf_token"]
        return c

    def test_consent_lifecycle_media_exif_stripping_notifications_and_isolation(self):
        teacher = self._login("teacher_a")
        parent = self._login("parent_a")
        sadmin = self._login("sadmin")
        admin_b = self._login("admin_b")
        other_teacher = self._login("teacher_other")
        student = self._login_student()

        jpg_bytes = create_jpeg_with_exif_bytes()

        # 1. Veli henüz rıza vermemişken öğretmen medya yükleyemez -> 403!
        no_consent_up = teacher.post(
            "/api/projects/proj_mert/media",
            files={"file": ("devre.jpg", jpg_bytes, "image/jpeg")},
            data={"caption": "İlk deneme"},
        )
        self.assertEqual(no_consent_up.status_code, 403)

        # 2. Veli açık rıza verir
        grant_res = parent.post("/api/parent/consents", json={"student_id": "stu_a"})
        self.assertEqual(grant_res.status_code, 200)
        self.assertTrue(grant_res.json()["is_active"])

        # 3. Öğretmen projeyi onaylar ve hem EXIF'li JPG hem MP4 video yükler
        approve_res = teacher.post("/api/projects/proj_mert/approve", json={"teacher_note": "Tebrikler Mert!"})
        self.assertEqual(approve_res.status_code, 200)

        up_jpg = teacher.post(
            "/api/projects/proj_mert/media",
            files={"file": ("devre_foto.jpg", jpg_bytes, "image/jpeg")},
            data={"caption": "Breadboard kurulumu"},
        )
        self.assertEqual(up_jpg.status_code, 200, up_jpg.text)
        jpg_media_id = up_jpg.json()["id"]

        up_mp4 = teacher.post(
            "/api/projects/proj_mert/media",
            files={"file": ("calisma_ani.mp4", create_valid_mp4_bytes(), "video/mp4")},
            data={"caption": "Radar çalışıyor"},
        )
        self.assertEqual(up_mp4.status_code, 200, up_mp4.text)
        mp4_media_id = up_mp4.json()["id"]

        # Sahte uzantılı / geçersiz magic-byte dosya reddedilmeli (400)
        bad_file = teacher.post(
            "/api/projects/proj_mert/media",
            files={"file": ("zararli.jpg", b"<html>script</html>", "image/jpeg")},
        )
        self.assertEqual(bad_file.status_code, 400)

        # 4. Veli bildirim almış olmalı ve hem JPG hem MP4 akışını izleyebilmeli; JPG EXIF temizlenmiş olmalı!
        notifs = parent.get("/api/notifications")
        self.assertEqual(notifs.status_code, 200)
        self.assertGreaterEqual(notifs.json()["unread_count"], 2)

        stream_jpg = parent.get(f"/api/media/{jpg_media_id}/stream")
        self.assertEqual(stream_jpg.status_code, 200)
        with Image.open(io.BytesIO(stream_jpg.content)) as streamed_img:
            self.assertEqual(len(streamed_img.getexif()), 0, "EXIF meta verisi tamamen silinmiş olmalı!")

        stream_mp4 = parent.get(f"/api/media/{mp4_media_id}/stream")
        self.assertEqual(stream_mp4.status_code, 200)

        # 5. Yetkisiz erişim denemeleri:
        # - super_admin -> 403
        self.assertEqual(sadmin.get(f"/api/media/{jpg_media_id}/stream").status_code, 403)
        # - student -> 403
        self.assertEqual(student.get(f"/api/media/{jpg_media_id}/stream").status_code, 403)
        # - Kurum B müdürü -> 404
        self.assertEqual(admin_b.get(f"/api/media/{jpg_media_id}/stream").status_code, 404)
        # - Atanmamış öğretmen -> 404
        self.assertEqual(other_teacher.get(f"/api/media/{jpg_media_id}/stream").status_code, 404)

        # 6. Veli rızayı geri çektiğinde mevcut medya erişimi ANINDA kapanmalı (403)!
        rev_res = parent.post("/api/parent/consents/stu_a/revoke")
        self.assertEqual(rev_res.status_code, 200)
        self.assertFalse(rev_res.json()["is_active"])

        self.assertEqual(parent.get(f"/api/media/{jpg_media_id}/stream").status_code, 403)
        self.assertEqual(teacher.get(f"/api/media/{jpg_media_id}/stream").status_code, 403)
        self.assertEqual(parent.get("/api/projects/proj_mert/media").json(), [])


if __name__ == "__main__":
    unittest.main()
