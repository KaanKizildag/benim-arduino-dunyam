import os
import sys
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import main


class TestApiUpload(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)

    def test_health_endpoint_works_without_telemetry_error(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json().get("status"), "healthy")

    def test_upload_endpoint_returns_result(self):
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
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), expected)
        mock_upload.assert_called_once_with("void setup() {}\nvoid loop() {}\n", "auto")


if __name__ == "__main__":
    unittest.main()
