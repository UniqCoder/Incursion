import itertools
import json
import os
import unittest
from unittest.mock import patch

from server import agent, engine, llm


class RepairHardeningTests(unittest.TestCase):
    def test_only_one_of_216_configurations_passes_all_hidden_cases(self):
        paths = [engine.INPUT, "archive/sales.csv", "imports/sales.csv", "out/clean.csv"]
        headers = engine.HEADER_MODES
        trims = (True, False)
        policies = ("stop", "keep", "skip")
        amounts = engine.AMOUNT_RULES
        total_combos = 0
        winners = []
        for path, header, trim, policy, amount in itertools.product(paths, headers, trims, policies, amounts):
            total_combos += 1
            verdict = engine.diagnose_repair(
                path,
                policy,
                "variant-check-01",
                header_mode=header,
                trim_items=trim,
                amount_rule=amount,
            )
            if verdict["accepted"]:
                winners.append((path, header, trim, policy, amount))
        self.assertEqual(total_combos, 216)
        self.assertEqual(winners, [(engine.INPUT, "case_insensitive", True, "skip", "nonnegative")])

    def test_diagnostic_categories_pinpoint_each_isolated_bug(self):
        self.assertEqual(
            engine.diagnose_repair("archive/sales.csv", "skip", "v1", header_mode="case_insensitive", trim_items=True, amount_rule="nonnegative")["failed_categories"],
            ["missing-input"],
        )
        self.assertEqual(
            engine.diagnose_repair(engine.INPUT, "skip", "v1", header_mode="strict", trim_items=True, amount_rule="nonnegative")["failed_categories"],
            ["header-mismatch"],
        )
        self.assertEqual(
            engine.diagnose_repair(engine.INPUT, "skip", "v1", header_mode="case_insensitive", trim_items=False, amount_rule="nonnegative")["failed_categories"],
            ["whitespace-untrimmed"],
        )
        self.assertEqual(
            engine.diagnose_repair(engine.INPUT, "stop", "v1", header_mode="case_insensitive", trim_items=True, amount_rule="nonnegative")["failed_categories"],
            ["invalid-row-handling"],
        )
        self.assertEqual(
            engine.diagnose_repair(engine.INPUT, "skip", "v1", header_mode="case_insensitive", trim_items=True, amount_rule="positive")["failed_categories"],
            ["amount-boundary"],
        )

    def test_live_preview_never_returns_hidden_variant_data(self):
        preview = engine.preview_repair(engine.INPUT, "case_insensitive", True, "skip", "nonnegative")
        self.assertTrue(preview["ok"])
        self.assertEqual(preview["rows"], [["Marker", 10], ["Free", 0]])


class AgenticGuardrailTests(unittest.TestCase):
    def test_redaction_strips_pii_and_session_secrets(self):
        session = {
            "id": "secret-session-token-123",
            "stage": "review",
            "name": "Alice Secret",
            "college": "Private University",
            "events": [{"sequence": 1, "kind": "workflow.completed", "detail": "private/path/file.csv", "time": "2027-01-01T00:00:00Z"}],
            "assessment": {
                "status": "flagged",
                "action": "hold_claim",
                "coverage": "complete",
                "policy": "saakshi.evidence.v2",
                "findings": [{"code": "runner-contradiction", "level": "flagged", "message": "Mismatch"}],
                "runner": {"attempted": 0, "succeeded": 0},
            },
        }
        redacted = llm.redact_session_context(session)
        serialized = json.dumps(redacted)
        for leak in ("secret-session-token-123", "Alice Secret", "Private University", "private/path/file.csv", "2027-01-01"):
            self.assertNotIn(leak, serialized)
        self.assertEqual(redacted["status"], "flagged")
        self.assertEqual(redacted["finding_codes"], ["runner-contradiction"])

    def test_guardrail_rejects_banned_terms_and_hallucinated_codes(self):
        context = {
            "status": "flagged",
            "finding_codes": ["runner-contradiction"],
            "verdict": {"passed": 2, "total": 6, "accepted": False},
        }
        ok, reason = llm.validate_grounded_text(
            {"summary": "This candidate is a cheater.", "reviewer_question": "Why?", "limit_note": "Limited."},
            context,
            ("summary", "reviewer_question", "limit_note"),
        )
        self.assertFalse(ok)
        self.assertTrue(reason.startswith("banned-term:"))

        ok2, reason2 = llm.validate_grounded_text(
            {"summary": "All checks passed with no contradiction.", "reviewer_question": "Why?", "limit_note": "Limited."},
            context,
            ("summary", "reviewer_question", "limit_note"),
        )
        self.assertFalse(ok2)
        self.assertEqual(reason2, "contradicts-flagged-status")

        ok3, reason3 = llm.validate_grounded_text(
            {"answer": "Flagged for capture-gap.", "cited_codes": ["capture-gap"]},
            context,
            ("answer",),
        )
        self.assertFalse(ok3)
        self.assertEqual(reason3, "invented-finding-code")

        ok4, reason4 = llm.validate_grounded_text(
            {"answer": "Flagged due to runner-contradiction under complete coverage.", "cited_codes": ["runner-contradiction"]},
            context,
            ("answer",),
        )
        self.assertTrue(ok4)
        self.assertIsNone(reason4)

        ok5, reason5 = llm.validate_grounded_text(
            {"summary": "The candidate already demonstrated competence and completed the challenge.", "reviewer_question": "Next?", "limit_note": "Limited."},
            {"status": "clear", "finding_codes": [], "verdict": None},
            ("summary", "reviewer_question", "limit_note"),
        )
        self.assertFalse(ok5)
        self.assertEqual(reason5, "premature-competence-claim")

    def test_offline_brief_counterfactuals_and_ask_work_multilingual(self):
        events = [{"kind": "workflow.completed", "run_id": "demo-run-1", "elapsed_seconds": 0}]
        assessment = agent.assess(events, {"coverage": "complete", "successful_runs": []}, require_runtime=True)
        dossier = agent.build_reviewer_dossier(events, assessment)
        self.assertEqual(dossier["risk_level"], "high")
        self.assertTrue(dossier["counterfactuals"])
        steps = agent.build_agent_steps(events, True, assessment, None, {"llm_used": False})
        self.assertEqual(len(steps), 6)

        context = llm.redact_session_context({"stage": "review", "events": events}, assessment=assessment, dossier=dossier)
        with patch.dict(os.environ, {"SAAKSHI_LLM_PROVIDER": "none"}):
            for lang in ("en", "mr", "hi"):
                brief = llm.generate_brief(context, language=lang)
                self.assertTrue(brief["summary"])
                self.assertFalse(brief["llm_used"])
            ans = llm.answer_question("What would change this decision?", context)
            self.assertIn("runner", ans["answer"].lower())


if __name__ == "__main__":
    unittest.main()
