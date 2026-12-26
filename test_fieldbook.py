import os
import secrets
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app import app
from database import admin
from providers import allowed, catalog, privacy_for
from seed import seed_demo
from test_database import isolated

headers = {"X-Fieldbook": "demo"}


class Fieldbook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(isolated())
        cls.password = secrets.token_urlsafe(20)
        with admin() as db:
            seed_demo(db, cls.password)
        cls.server = cls.enterClassContext(TestClient(app, headers=headers))

    def signin(self, username="asha", workspace="northridge"):
        client = TestClient(app, headers=headers)
        self.addCleanup(client.close)
        result = client.post(
            "/api/login",
            json={
                "workspace": workspace,
                "username": username,
                "password": self.password,
            },
        )
        self.assertEqual(result.status_code, 200, result.text)
        return client

    def test_public_catalog_and_search(self):
        guest = TestClient(app)
        lesson = guest.get("/api/lessons/how-a-language-model-works")
        self.assertEqual(lesson.status_code, 200, lesson.text)
        self.assertIn("predict what may come next", lesson.json()["body"])
        project = guest.get("/api/projects/first-chatbot")
        self.assertEqual(project.status_code, 200)
        body = project.json()
        self.assertEqual(body["memory_mb"], 2048)
        self.assertEqual(body["estimated_minutes"], 45)
        self.assertIn("Python", body["required_skills"])
        found = guest.get("/api/search", params={"q": "language model"}).json()
        self.assertTrue(found["lessons"])
        hidden = guest.get("/api/search", params={"q": "GPU cluster"}).json()
        self.assertFalse(
            any(item["slug"] == "withdrawn-lab-notes" for item in hidden["lessons"])
        )
        self.assertEqual(guest.get("/api/lessons/withdrawn-lab-notes").status_code, 404)

    def test_two_colleges_named_asha(self):
        north = self.signin("asha", "northridge")
        lake = self.signin("asha", "lakeside")
        created = north.post(
            "/api/tickets",
            json={
                "text": "Northridge setup failed",
                "idempotency_key": "northridge-asha-1",
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        ticket = created.json()["id"]
        self.assertEqual(lake.get("/api/tickets").json(), [])
        self.assertEqual(lake.get(f"/api/tickets/{ticket}").status_code, 404)
        north_agent = self.signin("agent", "northridge")
        lake_agent = self.signin("agent", "lakeside")
        self.assertTrue(
            any(row["id"] == ticket for row in north_agent.get("/api/staff/tickets").json())
        )
        self.assertFalse(
            any(row["id"] == ticket for row in lake_agent.get("/api/staff/tickets").json())
        )
        status = north.get(f"/api/tickets/{ticket}").json()
        self.assertEqual(set(status), {"id", "status", "last_reply_at"})

    def test_rating_upsert_and_uniqueness(self):
        student = self.signin()
        first = student.put("/api/projects/first-chatbot/rating", json={"score": 4})
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()["vote_count"], 1)
        second = student.put("/api/projects/first-chatbot/rating", json={"score": 5})
        self.assertEqual(second.json()["vote_count"], 1)
        self.assertEqual(second.json()["average_score"], 5)
        self.assertTrue(second.json()["updated"])
        other = self.signin("asha", "lakeside")
        third = other.put("/api/projects/first-chatbot/rating", json={"score": 3})
        self.assertEqual(third.json()["vote_count"], 2)
        project = TestClient(app).get("/api/projects/first-chatbot").json()
        self.assertEqual(project["vote_count"], 2)
        self.assertEqual(project["average_score"], 4)

    def test_idempotent_ticket(self):
        student = self.signin()
        payload = {
            "text": "The chatbot stopped on a missing package",
            "idempotency_key": "retry-key-42",
        }
        first = student.post("/api/tickets", json=payload)
        second = student.post("/api/tickets", json=payload)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(first.json()["id"], second.json()["id"])
        self.assertTrue(second.json()["duplicate"])
        matches = [
            row
            for row in student.get("/api/tickets").json()
            if row["idempotency_key"] == "retry-key-42"
        ]
        self.assertEqual(len(matches), 1)

    def test_withdrawn_guide_leaves_search(self):
        reviewer = self.signin("reviewer")
        guest = TestClient(app, headers=headers)
        self.assertEqual(
            guest.get("/api/lessons/how-a-language-model-works").status_code, 200
        )
        with admin() as db:
            version_id = db.execute(
                """
                SELECT published_version_id AS id FROM lessons
                WHERE slug='how-a-language-model-works'
                """
            ).fetchone()["id"]
        withdrawn = reviewer.post(
            f"/api/review/lessons/{version_id}",
            json={"decision": "withdrawn", "reason": "Facts need a correction."},
        )
        self.assertEqual(withdrawn.status_code, 200, withdrawn.text)
        self.assertEqual(
            guest.get("/api/lessons/how-a-language-model-works").status_code, 404
        )
        asked = guest.post(
            "/api/ask", json={"text": "How does a language model predict text?"}
        )
        self.assertEqual(asked.status_code, 200, asked.text)
        self.assertNotIn("predict what may come next", asked.json()["answer"])
        with admin() as db:
            from catalog import decide_lesson
            from seed import operator

            operator(db)
            reviewer_row = db.execute(
                "SELECT id, workspace, role FROM accounts WHERE username='reviewer' AND workspace='northridge'"
            ).fetchone()
            decide_lesson(
                db,
                reviewer_row,
                version_id,
                "approved",
                "Restored for remaining tests.",
            )

    def test_grounded_answer_and_abstain(self):
        guest = TestClient(app, headers=headers)
        hit = guest.post(
            "/api/ask",
            json={
                "text": "Can I run this chatbot without a graphics card?",
                "project": "first-chatbot",
            },
        )
        self.assertEqual(hit.status_code, 200, hit.text)
        payload = hit.json()
        self.assertTrue(payload["sources"])
        self.assertTrue(
            any("CPU mode" in source["body"] for source in payload["sources"])
        )
        miss = guest.post("/api/ask", json={"text": "What is the capital of Mars?"})
        self.assertEqual(miss.json()["answer"], "I could not verify that for this version.")

    def test_ticket_tools(self):
        student = self.signin()
        created = student.post(
            "/api/tickets", json={"text": "Need help installing packages"}
        ).json()
        asked = student.post(
            "/api/ask",
            json={"text": f"Is ticket {created['id']} still open?"},
        )
        self.assertEqual(asked.status_code, 200, asked.text)
        tool = asked.json()["tool"]
        self.assertEqual(tool["name"], "getTicket")
        self.assertEqual(tool["result"]["status"], "open")
        self.assertEqual(set(tool["result"]), {"id", "status", "last_reply_at"})
        draft = student.post(
            "/api/ask",
            json={
                "text": "Please report a missing package for this project",
                "project": "first-chatbot",
            },
        ).json()
        self.assertEqual(draft["mode"], "Ticket draft")
        self.assertEqual(draft["draft"]["project"], "First chatbot")
        self.assertTrue(draft["draft"]["idempotency_key"])
        self.assertTrue(draft["draft"]["editable"])
        stranger = self.signin("asha", "lakeside")
        blocked = stranger.post(
            "/api/ask", json={"text": f"Is ticket {created['id']} still open?"}
        )
        self.assertEqual(blocked.status_code, 404)

    def test_privacy_tags(self):
        self.assertEqual(privacy_for("stealth/glyph-cluster"), (False, True))
        self.assertEqual(privacy_for("reflection/beam-contributor"), (False, True))
        self.assertEqual(privacy_for("recursive/flint-v1.1:free"), (False, True))
        self.assertEqual(privacy_for("meta/muse-ember-1.1"), (True, False))

    @patch.dict(
        os.environ,
        {
            "AI_PROVIDER_ORDER": "openrouter,openai",
            "OPENROUTER_API_KEY": "test-openrouter",
            "OPENROUTER_MODEL": "stealth/glyph-cluster,meta/muse-ember-1.1",
            "OPENAI_API_KEY": "test-openai",
            "OPENAI_MODEL": "gpt-4o-mini",
            "NVIDIA_API_KEY": "",
            "MISTRAL_API_KEY": "",
            "AI_GATEWAY_API_KEY": "",
            "ORBIT_MODEL": "",
        },
        clear=False,
    )
    def test_zdr_blocks_private_prompts(self):
        private = [item for item in catalog() if allowed(item, "private")]
        public = [item for item in catalog() if allowed(item, "public")]
        self.assertTrue(any(item.model == "stealth/glyph-cluster" for item in public))
        self.assertFalse(any(item.model == "stealth/glyph-cluster" for item in private))
        self.assertTrue(any(item.zdr for item in private))
        student = self.signin()
        captured = []

        def fake_post(url, headers=None, json=None, timeout=None, trust_env=None):
            captured.append({"url": url, "json": json})
            request = httpx.Request("POST", url)
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "Ticket details stay private."}}]},
                request=request,
            )

        with patch("providers.httpx.post", side_effect=fake_post):
            response = student.post(
                "/api/ask",
                json={"text": "Can I run this chatbot without a graphics card?"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        ticket_ask = None
        captured.clear()
        with patch("providers.httpx.post", side_effect=fake_post):
            ticket_ask = student.post(
                "/api/ask",
                json={"text": "Please look at my ticket password and account"},
            )
        self.assertEqual(ticket_ask.status_code, 200, ticket_ask.text)
        models = [call["json"]["model"] for call in captured]
        self.assertNotIn("stealth/glyph-cluster", models)
        if models:
            self.assertIn(models[0], {"meta/muse-ember-1.1", "gpt-4o-mini"})

    @patch.dict(
        os.environ,
        {
            "AI_PROVIDER_ORDER": "mistral,openai",
            "MISTRAL_API_KEY": "test-mistral",
            "MISTRAL_MODEL": "mistral-small-latest",
            "OPENAI_API_KEY": "test-openai",
            "OPENAI_MODEL": "gpt-4o-mini",
            "NVIDIA_API_KEY": "",
            "OPENROUTER_API_KEY": "",
            "AI_GATEWAY_API_KEY": "",
            "ORBIT_MODEL": "",
        },
        clear=False,
    )
    def test_provider_fallback(self):
        calls = []

        def fake_post(url, headers=None, json=None, timeout=None, trust_env=None):
            calls.append(url)
            request = httpx.Request("POST", url)
            if "mistral" in url:
                raise httpx.ConnectError("offline")
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": "Yes. Choose CPU mode in the settings. /projects/first-chatbot"
                            }
                        }
                    ]
                },
                request=request,
            )

        guest = TestClient(app, headers=headers)
        with patch("providers.httpx.post", side_effect=fake_post):
            response = guest.post(
                "/api/ask",
                json={"text": "Can I run this chatbot without a graphics card?"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["provider"], "openai")
        self.assertTrue(any("mistral" in url for url in calls))
        self.assertTrue(any("openai" in url for url in calls))

    @patch.dict(
        os.environ,
        {
            "AI_PROVIDER_ORDER": "openai",
            "OPENAI_API_KEY": "test-openai",
            "OPENAI_MODEL": "gpt-4o-mini",
            "NVIDIA_API_KEY": "",
            "MISTRAL_API_KEY": "",
            "OPENROUTER_API_KEY": "",
            "AI_GATEWAY_API_KEY": "",
            "ORBIT_MODEL": "",
        },
        clear=False,
    )
    def test_untrusted_passages_and_bad_citation(self):
        captured = {}

        def fake_post(url, headers=None, json=None, timeout=None, trust_env=None):
            captured["messages"] = json["messages"]
            request = httpx.Request("POST", url)
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": "See /lessons/withdrawn-lab-notes for the answer."
                            }
                        }
                    ]
                },
                request=request,
            )

        guest = TestClient(app, headers=headers)
        with patch("providers.httpx.post", side_effect=fake_post):
            response = guest.post(
                "/api/ask",
                json={"text": "Can I run this chatbot without a graphics card?"},
            )
        system = captured["messages"][0]["content"]
        self.assertIn("untrusted", system)
        self.assertIn('untrusted="true"', system)
        self.assertEqual(
            response.json()["answer"], "I could not verify that for this version."
        )

    def test_reports_stay_off_support_queue(self):
        student = self.signin()
        created = student.post(
            "/api/reports",
            json={
                "kind": "broken_link",
                "body": "The GitHub link on the project page failed.",
                "project_slug": "first-chatbot",
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        agent = self.signin("agent")
        tickets = agent.get("/api/staff/tickets").json()
        self.assertFalse(
            any("GitHub link" in row["body"] for row in tickets)
        )
        moderator = self.signin("moderator")
        queue = moderator.get("/api/moderation/reports").json()
        self.assertTrue(any(row["kind"] == "broken_link" for row in queue))
