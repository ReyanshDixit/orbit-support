import os
import tempfile
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app import app

headers = {"X-Orbit": "demo"}


class Portal(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, ORBIT_DB=directory + "/test.db", ORBIT_MODEL=""))
        self.client = self.enterContext(TestClient(app, headers=headers))
        self.client.get("/")

    def ask(self, text):
        return self.client.post("/ask", json={"text": text}).json()

    def test_sources(self):
        for topic in ["Refunds", "Cancellations", "Billing", "Privacy"]:
            self.assertEqual(self.ask(topic)["sources"][0]["title"], topic)
        self.assertFalse(self.ask("Where is the moon?")["sources"])

    def test_isolation(self):
        other = TestClient(app, headers=headers)
        self.assertEqual(other.get("/tickets").status_code, 401)
        other.get("/")
        self.assertEqual(self.client.post("/tickets", json={"text": "Test invoice"}).status_code, 201)
        self.assertEqual(other.get("/tickets").json(), [])
        other.delete("/tickets")
        self.assertEqual(self.client.get("/tickets").json()[0]["body"], "Test invoice")
        self.client.delete("/tickets")
        self.assertEqual(self.client.get("/tickets").json(), [])

    def test_invalid(self):
        for text in ("   ", "a" * 801):
            self.assertEqual(self.client.post("/tickets", json={"text": text}).status_code, 422)
        self.assertEqual(TestClient(app).post("/ask", json={"text": "refund"}).status_code, 403)

    @patch.dict(os.environ, ORBIT_MODEL="fake")
    @patch("app.httpx.post")
    def test_model(self, post):
        post.return_value.raise_for_status.return_value.json.return_value = {"message": {"content": "Seven days"}}
        self.assertEqual(self.ask("refund")["answer"], "Seven days")
        self.assertIn("seven days", post.call_args.kwargs["json"]["messages"][0]["content"])
        post.side_effect = httpx.ConnectError("offline")
        self.assertIn("unavailable", self.ask("refund")["mode"])

    def staff(self):
        password = os.urandom(16).hex()
        self.enterContext(patch.dict(os.environ, ORBIT_STAFF_PASSWORD=password))
        client = TestClient(app, headers=headers)
        client.auth = ("staff", password)
        return client

    def test_staff_access(self):
        with patch.dict(os.environ, ORBIT_STAFF_PASSWORD=""):
            self.assertEqual(self.client.get("/staff/tickets").status_code, 503)
        self.staff()
        for path in ("/staff/", "/staff/tickets", "/staff/events"):
            self.assertEqual(self.client.get(path).status_code, 401)
        for action in ("reply", "close"):
            response = self.client.post("/staff/tickets/abc/" + action, json={"text": "Unauthorized"})
            self.assertEqual(response.status_code, 401)

    def test_workflow(self):
        staff = self.staff()
        other = TestClient(app, headers=headers)
        other.get("/")
        tid = self.client.post("/tickets", json={"text": "Invoice issue"}).json()["id"]
        path = "/staff/tickets/" + tid
        self.assertEqual(staff.get("/staff/tickets").json()[0]["status"], "open")
        for text in ("First reply", "Second reply"):
            response = staff.post(path + "/reply", json={"text": text})
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.json()["status"], "answered")
        self.assertEqual(staff.post(path + "/close").status_code, 200)
        self.assertEqual(staff.post(path + "/reply", json={"text": "Late reply"}).status_code, 409)
        row = self.client.get("/tickets").json()[0]
        self.assertEqual(row["status"], "closed")
        self.assertEqual([r["body"] for r in row["replies"]], ["First reply", "Second reply"])
        self.assertEqual(other.get("/tickets").json(), [])
        self.client.delete("/tickets")
        self.assertEqual(staff.post(path + "/close").status_code, 404)
        from app import connect
        from contextlib import closing
        with closing(connect()) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM replies").fetchone()[0], 0)

    def test_legacy_ticket_migration(self):
        import sqlite3
        from contextlib import closing
        from workflow import migrate

        with closing(sqlite3.connect(":memory:")) as db:
            db.row_factory = sqlite3.Row
            db.execute("CREATE TABLE tickets(id TEXT PRIMARY KEY, owner TEXT, body TEXT, created TEXT)")
            db.execute("INSERT INTO tickets VALUES('old','user','Legacy issue','2026-12-25')")
            migrate(db)
            migrate(db)
            row = db.execute("SELECT body, status FROM tickets").fetchone()
            self.assertEqual(tuple(row), ("Legacy issue", "open"))
