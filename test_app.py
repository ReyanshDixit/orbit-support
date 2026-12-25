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
