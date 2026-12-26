import hashlib
import secrets
import sqlite3
import tempfile
import unittest
from contextlib import closing

from fastapi.testclient import TestClient

from app import app
from database import admin, provision, scope
from manage import transfer
from seed import seed_demo
from test_database import isolated

headers = {"X-Fieldbook": "demo"}


class Portal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(isolated())
        cls.password = secrets.token_urlsafe(20)
        with admin() as db:
            seed_demo(db, cls.password)
            for tenant in ("alpha", "beta"):
                for username in ("jane", "john", "agent"):
                    provision(
                        db,
                        tenant,
                        username,
                        "support_agent" if username == "agent" else "student",
                        cls.password,
                    )
        cls.server = cls.enterClassContext(TestClient(app, headers=headers))

    def setUp(self):
        self.client = self.signin()
        self.client.delete("/api/tickets")

    def signin(self, username="jane", tenant="alpha"):
        client = TestClient(app, headers=headers)
        self.addCleanup(client.close)
        result = client.post(
            "/api/login",
            json={"workspace": tenant, "username": username, "password": self.password},
        )
        self.assertEqual(result.status_code, 200, result.text)
        return client

    def test_session(self):
        client = TestClient(app, headers=headers)
        self.assertEqual(client.get("/api/tickets").status_code, 401)
        self.assertEqual(client.get("/api/events").status_code, 401)
        data = {"workspace": "alpha", "username": "jane", "password": self.password}
        self.assertEqual(
            client.post("/api/login", json={**data, "password": "wrong" * 4}).status_code,
            401,
        )
        self.assertEqual(
            client.post("/api/login", json={**data, "role": "support_agent"}).status_code,
            422,
        )
        old = self.client.cookies["orbit_session"]
        self.client.post("/api/login", json=data)
        client.cookies.set("orbit_session", old)
        self.assertEqual(client.get("/api/tickets").status_code, 401)
        token = self.client.cookies["orbit_session"]
        self.client.post("/api/logout")
        client.cookies.set("orbit_session", token)
        self.assertEqual(client.get("/api/tickets").status_code, 401)

    def test_isolation(self):
        tid = self.client.post("/api/tickets", json={"text": "Private invoice"}).json()["id"]
        for other in (self.signin("john"), self.signin("jane", "beta")):
            self.assertEqual(other.get("/api/tickets").json(), [])
            other.delete("/api/tickets")
        staff = self.signin("agent", "beta")
        self.assertEqual(staff.get("/api/staff/tickets").json(), [])
        self.assertEqual(staff.get("/api/tickets").status_code, 403)
        for action in ("close", "reply"):
            url = f"/api/staff/tickets/{tid}/{action}"
            self.assertEqual(staff.post(url, json={"text": "Hello"}).status_code, 404)
            self.assertEqual(
                self.client.post(url, json={"text": "Hello"}).status_code, 403
            )
        self.assertEqual(self.client.get("/api/tickets").json()[0]["status"], "open")
        self.assertEqual(self.client.get("/api/staff/events").status_code, 403)
        self.assertEqual(staff.get("/api/events").status_code, 403)
        with admin() as db:
            self.assertFalse(db.execute("SELECT * FROM tickets").fetchall())
            scope(db, {"workspace": "beta", "role": "support_agent", "id": 1})
            self.assertFalse(db.execute("SELECT * FROM tickets").fetchall())

    def test_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = tmp + "/sample.db"
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("CREATE TABLE tickets(id,owner,body,created,status)")
                db.execute(
                    "INSERT INTO tickets VALUES('old','hash','Hello','2026-12-25 00:00:00','closed')"
                )
                db.execute("CREATE TABLE replies(id,ticket,body,created)")
                db.execute(
                    "INSERT INTO replies VALUES(1,'old','Hi there','2026-12-26 00:00:00')"
                )
            with admin() as db:
                self.assertEqual(transfer(db, path, "hash", "alpha", "jane"), 1)
            row = self.client.get("/api/tickets").json()[0]
            self.assertEqual(row["status"], "closed")
            self.assertEqual(row["replies"][0]["body"], "Hi there")

    def test_invalid(self):
        for text in ("   ", "a" * 801):
            self.assertEqual(
                self.client.post("/api/tickets", json={"text": text}).status_code, 422
            )
        self.assertEqual(
            TestClient(app).post("/api/ask", json={"text": "refund"}).status_code, 403
        )
        self.assertEqual(
            self.client.put("/api/projects/first-chatbot/rating", json={"score": 8}).status_code,
            422,
        )

    def test_workflow(self):
        staff = self.signin("agent")
        other = self.signin("john")
        other.get("/api/session")
        tid = self.client.post("/api/tickets", json={"text": "Invoice issue"}).json()["id"]
        path = "/api/staff/tickets/" + tid
        self.assertEqual(staff.get("/api/staff/tickets").json()[0]["status"], "open")
        self.assertEqual(staff.post(path + "/assign").status_code, 200)
        for text in ("First reply", "Second reply"):
            response = staff.post(path + "/reply", json={"text": text})
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.json()["status"], "answered")
        self.assertEqual(staff.post(path + "/close").status_code, 200)
        self.assertEqual(
            staff.post(path + "/reply", json={"text": "Late reply"}).status_code, 409
        )
        row = self.client.get("/api/tickets").json()[0]
        self.assertEqual(row["status"], "closed")
        self.assertEqual(
            [r["body"] for r in row["replies"]], ["First reply", "Second reply"]
        )
        self.assertEqual(other.get("/api/tickets").json(), [])
        self.client.delete("/api/tickets")
        self.assertEqual(staff.post(path + "/close").status_code, 404)
        with admin() as db:
            scope(db, {"workspace": "alpha", "role": "support_agent", "id": 1})
            self.assertFalse(
                db.execute(
                    "SELECT * FROM ticket_replies WHERE ticket=%s", (tid,)
                ).fetchall()
            )

    def test_expiration(self):
        token = self.client.cookies["orbit_session"]
        with admin() as db:
            db.execute(
                "UPDATE sessions SET expires=now()-interval '1 second' WHERE digest=%s",
                (hashlib.sha256(token.encode()).hexdigest(),),
            )
        self.assertEqual(self.client.get("/api/tickets").status_code, 401)
        self.assertEqual(self.client.get("/api/events").status_code, 401)

    def test_database_scope(self):
        tid = self.client.post("/api/tickets", json={"text": "Scoped issue"}).json()["id"]
        self.signin("agent").post(
            f"/api/staff/tickets/{tid}/reply", json={"text": "Private answer"}
        )
        with admin() as db:
            for tenant, username, count in [
                ("alpha", "agent", 1),
                ("alpha", "john", 0),
                ("beta", "agent", 0),
            ]:
                user = db.execute(
                    "SELECT * FROM accounts WHERE workspace=%s AND username=%s",
                    (tenant, username),
                ).fetchone()
                scope(db, user)
                self.assertEqual(
                    len(
                        db.execute(
                            "SELECT * FROM ticket_replies WHERE ticket=%s", (tid,)
                        ).fetchall()
                    ),
                    count,
                )
                if not count:
                    self.assertEqual(
                        db.execute(
                            "UPDATE tickets SET status='closed' WHERE id=%s", (tid,)
                        ).rowcount,
                        0,
                    )
            self.assertEqual(
                self.client.get("/api/tickets").json()[0]["status"], "answered"
            )
