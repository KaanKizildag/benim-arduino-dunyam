import os
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import main
from app.auth.security import hash_secret
from app.db.models import ClassStudent, Classroom, Institution, User
from app.db.session import get_session_local, init_db, reset_db_engine
from app.services.auth_service import clear_rate_limit_cache


class TestApiUpload(unittest.TestCase):
    def setUp(self):
        clear_rate_limit_cache()
        self._tmpdir = tempfile.TemporaryDirectory()
        self._old_db = os.environ.get("DATABASE_URL")
        self._old_secret = os.environ.get("JWT_SECRET_KEY")
        db_path = os.path.join(self._tmpdir.name, "upload_test.db").replace("\\", "/")
        self._db_url = f"sqlite:///{db_path}"
        os.environ["DATABASE_URL"] = self._db_url
        os.environ["JWT_SECRET_KEY"] = "test-upload-jwt-secret-key-at-least-32-chars!"
        reset_db_engine(self._db_url)
        init_db()

        with get_session_local()() as db:
            inst = Institution(
                id="inst_upload_test",
                name="Upload Test Okulu",
                slug="upload-test-okulu",
                status="active",
            )
            db.add(inst)
            db.flush()
            cls = Classroom(
                id="cls_upload_test",
                institution_id=inst.id,
                name="5-A",
                grade_level="5",
                join_code="UPLD12",
                is_active=True,
            )
            student = User(
                id="stu_upload_test",
                institution_id=inst.id,
                role="student",
                username=None,
                email=None,
                display_name="Deniz",
                avatar="🦊",
                pin_hash=hash_secret("1234"),
                is_active=True,
            )
            db.add_all([cls, student])
            db.flush()
            db.add(
                ClassStudent(
                    institution_id=inst.id,
                    class_id=cls.id,
                    student_id=student.id,
                )
            )
            db.commit()

        self.client = TestClient(main.app)

    def tearDown(self):
        clear_rate_limit_cache()
        reset_db_engine("sqlite:///:memory:")
        if self._old_db is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = self._old_db
        if self._old_secret is None:
            os.environ.pop("JWT_SECRET_KEY", None)
        else:
            os.environ["JWT_SECRET_KEY"] = self._old_secret
        self._tmpdir.cleanup()

    def _login_student(self) -> str:
        res = self.client.post(
            "/api/auth/student-login",
            json={"join_code": "UPLD12", "student_id": "stu_upload_test", "pin": "1234"},
        )
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()["csrf_token"]

    def test_health_endpoint_works_without_telemetry_error(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json().get("status"), "healthy")

    def test_upload_endpoint_requires_authentication(self):
        res = self.client.post(
            "/api/upload",
            json={"code": "void setup() {}\nvoid loop() {}\n", "port": "auto"},
        )
        self.assertEqual(res.status_code, 401)

    def test_upload_endpoint_returns_result_for_authenticated_student(self):
        csrf = self._login_student()
        expected = {
            "success": True,
            "status": "HEX_READY_FOR_WEBSERIAL",
            "compiled": True,
            "hex": ":00000001FF\n",
        }
        with patch("main.compile_and_upload", return_value=expected) as mock_upload:
            res = self.client.post(
                "/api/upload",
                json={"code": "void setup() {}\nvoid loop() {}\n", "port": "auto"},
                headers={"X-CSRF-Token": csrf},
            )
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json(), expected)
        mock_upload.assert_called_once_with("void setup() {}\nvoid loop() {}\n", "auto")

    def test_fix_code_passes_server_model_key_and_ollama_url(self):
        csrf = self._login_student()
        with patch(
            "app.services.settings_service.resolve_server_model_and_key",
            return_value=("ollama/qwen2.5-coder:1.5b", "secret-key", "http://ollama.local:11434"),
        ), patch(
            "main.fix_arduino_code",
            return_value="void setup() {}\nvoid loop() {}\n",
        ) as mock_fix:
            res = self.client.post(
                "/api/fix-code",
                json={
                    "code": "void setup() { bad }\nvoid loop() {}\n",
                    "error": "error: 'bad' was not declared in this scope",
                    "project_context": "Gece lambası projesi",
                },
                headers={"X-CSRF-Token": csrf},
            )
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["fixed_code"], "void setup() {}\nvoid loop() {}\n")
        mock_fix.assert_called_once_with(
            code="void setup() { bad }\nvoid loop() {}\n",
            error="error: 'bad' was not declared in this scope",
            project_context="Gece lambası projesi",
            model="ollama/qwen2.5-coder:1.5b",
            api_key="secret-key",
            ollama_url="http://ollama.local:11434",
        )


if __name__ == "__main__":
    unittest.main()
