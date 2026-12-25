import os
import secrets
import sqlite3
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app import app
from database import admin, provision, scope
from manage import transfer
from test_database import isolated

headers = {"X-Orbit": "demo"}


class Portal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(isolated())
        cls.password = secrets.token_urlsafe(20)
        with admin() as db:
            for tenant in ("alpha", "beta"):
                for username in ("jane", "john", "agent"):
                    provision(
                        db,
                        tenant,
                        username,
                        "staff" if username == "agent" else "customer",
                        cls.password,
                    )
        cls.server = cls.enterClassContext(TestClient(app, headers=headers))

    def setUp(self):
        self.client = self.signin()
        self.client.delete("/tickets")

    def signin(self, username="jane", tenant="alpha"):
        client = TestClient(app, headers=headers)
        self.addCleanup(client.close)
        result = client.post(
            "/login",
            json={"tenant": tenant, "username": username, "password": self.password},
        )
        self.assertEqual(result.status_code, 200, result.text)
        return client

    def test_session(self):
        client = TestClient(app, headers=headers)
        self.assertEqual(client.get("/tickets").status_code, 401)
        self.assertEqual(client.get("/events").status_code, 401)
        data = {"tenant": "alpha", "username": "jane", "password": self.password}
        self.assertEqual(
            client.post("/login", json={**data, "password": "wrong" * 4}).status_code,
            401,
        )
        self.assertEqual(
            client.post("/login", json={**data, "role": "staff"}).status_code, 422
        )
        old = self.client.cookies["orbit_session"]
        self.client.post("/login", json=data)
        client.cookies.set("orbit_session", old)
        self.assertEqual(client.get("/tickets").status_code, 401)
        token = self.client.cookies["orbit_session"]
        self.client.post("/logout")
        client.cookies.set("orbit_session", token)
        self.assertEqual(client.get("/tickets").status_code, 401)

    def test_isolation(self):
        tid = self.client.post("/tickets", json={"text": "Private invoice"}).json()[
            "id"
        ]
        for other in (self.signin("john"), self.signin("jane", "beta")):
            self.assertEqual(other.get("/tickets").json(), [])
            other.delete("/tickets")
        staff = self.signin("agent", "beta")
        self.assertEqual(staff.get("/staff/tickets").json(), [])
        self.assertEqual(staff.get("/tickets").status_code, 403)
        for action in ("close", "reply"):
            url = f"/staff/tickets/{tid}/{action}"
            self.assertEqual(staff.post(url, json={"text": "Hello"}).status_code, 404)
            self.assertEqual(
                self.client.post(url, json={"text": "Hello"}).status_code, 403
            )
        self.assertEqual(self.client.get("/tickets").json()[0]["status"], "open")
        self.assertEqual(self.client.get("/staff/events").status_code, 403)
        self.assertEqual(staff.get("/events").status_code, 403)
        with admin() as db:
            self.assertFalse(db.execute("SELECT * FROM tickets").fetchall())
            scope(db, {"tenant": "beta", "role": "staff", "id": 1})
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
            row = self.client.get("/tickets").json()[0]
            self.assertEqual(row["status"], "closed")
            self.assertEqual(row["replies"][0]["body"], "Hi there")

    def ask(self, text):
        return self.client.post("/ask", json={"text": text}).json()

    def test_sources(self):
        for topic in ["Refunds", "Cancellations", "Billing", "Privacy"]:
            self.assertEqual(self.ask(topic)["sources"][0]["title"], topic)
        self.assertFalse(self.ask("Where is the moon?")["sources"])

    def test_invalid(self):
        for text in ("   ", "a" * 801):
            self.assertEqual(
                self.client.post("/tickets", json={"text": text}).status_code, 422
            )
        self.assertEqual(
            TestClient(app).post("/ask", json={"text": "refund"}).status_code, 403
        )

    @patch.dict(os.environ, ORBIT_MODEL="fake")
    @patch("app.httpx.post")
    def test_model(self, post):
        post.return_value.raise_for_status.return_value.json.return_value = {
            "message": {"content": "Seven days"}
        }
        self.assertEqual(self.ask("refund")["answer"], "Seven days")
        self.assertIn(
            "seven days", post.call_args.kwargs["json"]["messages"][0]["content"]
        )
        post.side_effect = httpx.ConnectError("offline")
        self.assertIn("unavailable", self.ask("refund")["mode"])

    def test_workflow(self):
        staff = self.signin("agent")
        other = self.signin("john")
        other.get("/")
        tid = self.client.post("/tickets", json={"text": "Invoice issue"}).json()["id"]
        path = "/staff/tickets/" + tid
        self.assertEqual(staff.get("/staff/tickets").json()[0]["status"], "open")
        for text in ("First reply", "Second reply"):
            response = staff.post(path + "/reply", json={"text": text})
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.json()["status"], "answered")
        self.assertEqual(staff.post(path + "/close").status_code, 200)
        self.assertEqual(
            staff.post(path + "/reply", json={"text": "Late reply"}).status_code, 409
        )
        row = self.client.get("/tickets").json()[0]
        self.assertEqual(row["status"], "closed")
        self.assertEqual(
            [r["body"] for r in row["replies"]], ["First reply", "Second reply"]
        )
        self.assertEqual(other.get("/tickets").json(), [])
        self.client.delete("/tickets")
        self.assertEqual(staff.post(path + "/close").status_code, 404)
        with admin() as db:
            scope(db, {"tenant": "alpha", "role": "staff", "id": 1})
            self.assertFalse(
                db.execute("SELECT * FROM replies WHERE ticket=%s", (tid,)).fetchall()
            )

    def test_expiration(self):
        import hashlib

        token = self.client.cookies["orbit_session"]
        with admin() as db:
            db.execute(
                "UPDATE sessions SET expires=now()-interval '1 second' WHERE digest=%s",
                (hashlib.sha256(token.encode()).hexdigest(),),
            )
        self.assertEqual(self.client.get("/tickets").status_code, 401)
        self.assertEqual(self.client.get("/events").status_code, 401)

    def test_database_scope(self):
        tid = self.client.post("/tickets", json={"text": "Scoped issue"}).json()["id"]
        self.signin("agent").post(
            f"/staff/tickets/{tid}/reply", json={"text": "Private answer"}
        )
        with admin() as db:
            for tenant, username, count in [
                ("alpha", "agent", 1),
                ("alpha", "john", 0),
                ("beta", "agent", 0),
            ]:
                user = db.execute(
                    "SELECT * FROM accounts WHERE tenant=%s AND username=%s",
                    (tenant, username),
                ).fetchone()
                scope(db, user)
                self.assertEqual(
                    len(
                        db.execute(
                            "SELECT * FROM replies WHERE ticket=%s", (tid,)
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
                self.client.get("/tickets").json()[0]["status"], "answered"
            )
