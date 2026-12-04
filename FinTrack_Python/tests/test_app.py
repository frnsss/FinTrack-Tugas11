import json
import tempfile
import unittest
from pathlib import Path

import app as fintrack


class FinTrackSmokeTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        fintrack.store = fintrack.JsonStore(Path(self.temp_dir.name) / "test-data.json")
        fintrack.app.config.update(TESTING=True, SECRET_KEY="test-secret")
        self.client = fintrack.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def csrf(self):
        response = self.client.get("/api/auth/csrf")
        self.assertEqual(response.status_code, 200)
        return response.get_json()["token"]

    def test_register_and_authenticate(self):
        token = self.csrf()
        response = self.client.post(
            "/api/auth/register",
            json={"fullName": "Test User", "email": "test@example.com", "password": "password123"},
            headers={"X-CSRF-TOKEN": token},
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["email"], "test@example.com")
        self.assertEqual(self.client.get("/api/auth/me").status_code, 200)

    def test_health(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")


if __name__ == "__main__":
    unittest.main()
