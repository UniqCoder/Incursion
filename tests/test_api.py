"""Drive the real HTTP service through each candidate and employer journey."""

import json
import os
import sqlite3
import threading
import time
import unittest
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import uvicorn

from server import engine, llm, main


class ApiJourneyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = TemporaryDirectory(prefix="saakshi-test-")
        cls.addClassCleanup(directory.cleanup)
        for patcher in (
            patch.object(main, "DATA", Path(directory.name)),
            patch.dict(os.environ, {"SAAKSHI_LLM_PROVIDER": "none"}),
        ):
            patcher.start()
            cls.addClassCleanup(patcher.stop)
        cls.server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=0, log_level="error"))
        thread = threading.Thread(target=cls.server.run, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 10)
        cls.addClassCleanup(setattr, cls.server, "should_exit", True)
        deadline = time.monotonic() + 30
        while not cls.server.started:
            if not thread.is_alive() or time.monotonic() > deadline:
                raise RuntimeError("The test server did not start")
            time.sleep(0.02)
        cls.base = f"http://127.0.0.1:{cls.server.servers[0].sockets[0].getsockname()[1]}/api"

    def setUp(self):
        main.app.state.write_buckets.clear()

    def call(self, path, body=None, headers=None):
        request = urllib.request.Request(
            self.base + path, data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", **(headers or {})},
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.load(error)

    def ok(self, path, body=None):
        status, payload = self.call(path, body)
        self.assertLess(status, 300, payload)
        return payload

    def start(self, persona):
        session = self.ok("/sessions", {"consent": True, "persona": persona})
        base = "/sessions/" + session["id"]
        return base, self.ok(base + "/capture", {})

    def answer(self, base):
        """Read the server-only variant straight from storage, as no API response may contain it."""
        connection = sqlite3.connect(main.DATA / "studio.sqlite3")
        try:
            row = connection.execute("SELECT snapshot FROM sessions WHERE id = ?", (base.split("/")[-1],)).fetchone()
        finally:
            connection.close()
        variant = json.loads(row[0])["challenge"]["variant"]
        return variant, {"attempt_id": str(uuid.uuid4()), "input_path": engine.INPUT, **engine.contract(variant)}

    def wrong(self, answer):
        return {**answer, "attempt_id": str(uuid.uuid4()), "trim_items": not answer["trim_items"]}

    def issue_card(self):
        base, _ = self.start("genuine")
        self.ok(base + "/repair", self.answer(base)[1])
        return base, self.ok(base + "/issue", {"include_inferred": True})["card_id"]

    def test_genuine_candidate_earns_discloses_and_revokes_a_card(self):
        base, session = self.start("genuine")
        self.assertEqual(session["stage"], "challenge")
        self.assertEqual(len(session["challenge"]["brief"]), 4)
        variant, answer = self.answer(base)
        self.assertNotIn(variant, json.dumps(session))

        failed = self.ok(base + "/repair", self.wrong(answer))
        self.assertEqual(failed["stage"], "challenge")
        self.assertNotIn(variant, json.dumps(failed))
        self.assertEqual(self.call(base + "/issue", {"include_inferred": False})[0], 409)

        self.assertEqual(self.ok(base + "/repair", answer)["verdict"]["passed"], 6)
        card_id = self.ok(base + "/issue", {"include_inferred": False})["card_id"]
        self.assertEqual(self.ok(f"/cards/{card_id}/status")["status"], "active")

        invite = self.ok(base + "/invite", {"employer": "Example Employer A", "fields": ["name"]})
        self.assertEqual(self.call("/reveals/" + invite["id"], {"code": "x" * 22})[0], 404)
        self.assertEqual(self.ok("/reveals/" + invite["id"], {"code": invite["code"]})["fields"], {"name": "Demo Candidate A"})
        self.assertEqual(self.call("/reveals/" + invite["id"], {"code": invite["code"]})[0], 410)

        self.ok(base + "/revoke", {})
        self.assertEqual(self.ok(f"/cards/{card_id}/status")["status"], "revoked")

    def test_revoking_a_card_blocks_an_unused_invitation(self):
        base, _ = self.issue_card()
        invite = self.ok(base + "/invite", {"employer": "Example Employer B", "fields": ["college"]})
        self.ok(base + "/revoke", {})
        self.assertEqual(self.call("/reveals/" + invite["id"], {"code": invite["code"]})[0], 410)

    def test_attempt_limit_holds_and_a_retried_request_is_not_counted_twice(self):
        base, _ = self.start("genuine")
        answer = self.answer(base)[1]
        first = self.wrong(answer)
        self.assertEqual(self.ok(base + "/repair", first)["attempts"], 1)
        self.assertEqual(self.ok(base + "/repair", first)["attempts"], 1)
        for _ in range(engine.MAX_ATTEMPTS - 1):
            self.ok(base + "/repair", self.wrong(answer))
        self.assertEqual(self.call(base + "/repair", answer)[0], 409)

    def test_padded_candidate_needs_a_reviewer_before_the_test(self):
        base, session = self.start("padded")
        self.assertEqual(session["stage"], "review")
        self.assertEqual(self.ok(base + "/review", {"outcome": "continue"})["stage"], "challenge")

    def test_scripted_candidate_never_reaches_the_test_or_a_skill(self):
        base, session = self.start("scripted")
        self.assertEqual(session["assessment"]["status"], "flagged")
        self.assertEqual(self.call(base + "/review", {"outcome": "continue"})[0], 409)
        self.ok(base + "/review", {"outcome": "insufficient"})
        card_id = self.ok(base + "/issue", {"include_inferred": True})["card_id"]
        payload = self.ok("/cards/" + card_id)["payload"]
        card = json.loads(main.base64.urlsafe_b64decode(payload + "==="))
        self.assertIsNone(card["tested"])
        self.assertEqual(card["inferred"], [])

    def test_other_origins_cannot_change_a_session(self):
        status, _ = self.call("/sessions", {"consent": True}, {"Origin": "https://attacker.example"})
        self.assertEqual(status, 403)

    def test_model_calls_never_hold_the_database(self):
        def write_during(result):
            def slow_model(*args, **kwargs):
                with main.db(write=True) as connection:
                    connection.execute("UPDATE cards SET revoked = revoked")
                return result
            return slow_model

        brief = {"summary": "From the model", "reviewer_question": "?", "limit_note": "."}
        with (
            patch.object(llm, "detect_provider", lambda: {"provider": "fake", "model": "fake", "configured": True}),
            patch.object(llm, "generate_brief", write_during(brief)),
            patch.object(llm, "answer_question", write_during({"answer": "ok"})),
        ):
            base, session = self.start("genuine")
            self.assertEqual(session["brief"]["summary"], "From the model")
            self.assertEqual(self.ok(base + "/ask", {"question": "Why?"})["answer"], "ok")


if __name__ == "__main__":
    unittest.main()
