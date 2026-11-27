import json
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request

BASE_URL = "http://127.0.0.1:8000"


class LostAndFoundAPITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = subprocess.Popen(
            [sys.executable, "app.py"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for _ in range(30):
            try:
                urllib.request.urlopen(BASE_URL + "/api/items", timeout=1)
                return
            except (urllib.error.URLError, TimeoutError):
                time.sleep(0.1)
        cls.fail("Server did not start")

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait(timeout=5)

    def setUp(self):
        status, data = self.request("POST", "/api/auth/login", {
            "email": "admin@sai.edu",
            "password": "admin123",
        })
        self.assertEqual(status, 200)

    def request(self, method, path, payload=None):
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if body else {}
        if getattr(self, "session_cookie", None):
            headers["Cookie"] = self.session_cookie
        request = urllib.request.Request(
            BASE_URL + path,
            data=body,
            method=method,
            headers=headers,
        )
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                set_cookie = response.headers.get("Set-Cookie")
                if set_cookie:
                    self.session_cookie = set_cookie.split(";", 1)[0]
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read().decode("utf-8"))

    def test_item_lifecycle(self):
        payload = {
            "title": "Test Calculator",
            "description": "Scientific calculator with blue cover",
            "category": "Electronics",
            "location": "Sai Library",
            "status": "lost",
            "date_reported": "2026-11-27",
            "reporter_name": "Test Student",
            "reporter_contact": "test@example.com",
        }
        status, created = self.request("POST", "/api/items", payload)
        self.assertEqual(status, 201)
        item_id = created["item"]["id"]

        status, detail = self.request("GET", f"/api/items/{item_id}")
        self.assertEqual(status, 200)
        self.assertEqual(detail["item"]["title"], "Test Calculator")

        status, updated = self.request("PATCH", f"/api/items/{item_id}", {"status": "resolved"})
        self.assertEqual(status, 200)
        self.assertEqual(updated["item"]["status"], "resolved")

        status, deleted = self.request("DELETE", f"/api/items/{item_id}")
        self.assertEqual(status, 200)

    def test_student_cannot_delete_item(self):
        login_status, data = self.request("POST", "/api/auth/logout")
        self.assertEqual(login_status, 200)

        payload = {
            "title": "Authorization Test",
            "description": "Protected delete test",
            "category": "Other",
            "location": "Campus",
            "status": "lost",
            "date_reported": "2026-11-27",
            "reporter_name": "Test Student",
            "reporter_contact": "student@example.com",
        }
        status, created = self.request("POST", "/api/items", payload)
        self.assertEqual(status, 401)

    def test_registration(self):
        status, result = self.request("POST", "/api/auth/register", {
            "name": "New Campus Student",
            "email": f"student-{time.time_ns()}@sai.edu",
            "password": "securepass123",
        })
        self.assertEqual(status, 201)

    def test_search_and_claim(self):
        payload = {
            "title": "Found Student ID",
            "description": "ID card found near the auditorium",
            "category": "Documents",
            "location": "Auditorium",
            "status": "found",
            "date_reported": "2026-11-27",
            "reporter_name": "Campus Staff",
            "reporter_contact": "staff@example.com",
        }
        status, created = self.request("POST", "/api/items", payload)
        item_id = created["item"]["id"]

        status, search = self.request("GET", "/api/items?search=Auditorium&category=Documents")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(search["count"], 1)

        status, claim = self.request("POST", f"/api/items/{item_id}/claims", {
            "claimant_name": "Claimant Name",
            "claimant_contact": "claimant@example.com",
            "proof_description": "The ID contains my name and registration number.",
        })
        self.assertEqual(status, 201)
        self.request("DELETE", f"/api/items/{item_id}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
