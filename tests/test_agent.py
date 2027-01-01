import unittest

from server import agent, engine


class EvidencePolicyTests(unittest.TestCase):
    def test_same_trace_requires_complete_coverage_for_flag(self):
        events = [
            {"kind": "workflow.opened"},
            {"kind": "workflow.mapping_changed"},
            {"kind": "workflow.completed", "run_id": "reported"},
        ]
        incomplete = {"coverage": "partial", "successful_runs": []}
        complete = {**incomplete, "coverage": "complete"}
        self.assertEqual(agent.assess(events, incomplete)["status"], "review")
        self.assertEqual(agent.assess(events, complete)["status"], "flagged")
        self.assertEqual(agent.assess(events, {**complete, "successful_runs": ["reported"]})["status"], "clear")

    def test_empty_evidence_abstains(self):
        decision = agent.assess([])
        self.assertEqual(decision["action"], "request_review")
        self.assertIn("completion-missing", {finding["code"] for finding in decision["findings"]})

    def test_identical_messages_with_distinct_receipts_qualify(self):
        events = [{"kind": "workflow.completed", "run_id": str(number)} for number in range(8)]
        receipts = {"coverage": "complete", "successful_runs": [event["run_id"] for event in events]}
        self.assertEqual(agent.assess(events, receipts)["status"], "clear")
        self.assertEqual(agent.assess(events)["status"], "review")

    def test_reused_receipt_asks_for_review(self):
        events = [{"kind": "workflow.completed", "run_id": "r1"}] * 2
        receipts = {"coverage": "complete", "successful_runs": ["r1"]}
        self.assertEqual(agent.assess(events, receipts)["status"], "review")

    def test_claim_planner_requires_ordered_work_and_an_executable_probe(self):
        credible = [
            {"kind": "workflow.error"},
            {"kind": "workflow.mapping_changed"},
            {"kind": "workflow.row_validation"},
            {"kind": "workflow.completed"},
        ]
        self.assertIsNone(engine.decide(credible[::-1]))
        decision = engine.decide(credible)
        self.assertEqual(decision["probe"]["suite"], engine.SUITE)
        self.assertEqual([claim["skill"] for claim in decision["claims"]], ["csv-repair", "data-cleaning"])

    def test_artifact_import_requires_work_after_import(self):
        events = [
            {"kind": "workflow.mapping_changed", "elapsed_seconds": 10},
            {"kind": "artifact.imported", "elapsed_seconds": 20},
            {"kind": "workflow.completed", "elapsed_seconds": 30},
        ]
        result = agent.assess(events)
        self.assertEqual(result["status"], "review")
        self.assertIn("contribution-unclear", {item["code"] for item in result["findings"]})

    def test_interval_check_collects_multiple_distinct_issues(self):
        events = [
            {"kind": "workflow.opened", "elapsed_seconds": 0},
            {"kind": "session.idle", "elapsed_seconds": 10},
            {"kind": "workflow.mapping_changed", "elapsed_seconds": 200},
            {"kind": "workflow.completed", "elapsed_seconds": 1500},
        ]
        codes = {item["code"] for item in agent.assess(events)["findings"]}
        self.assertIn("idle-unresolved", codes)
        self.assertIn("unaccounted-interval", codes)

    def test_judge_checks_independent_variants_and_detects_partial_repairs(self):
        self.assertNotEqual(engine.seeded_cases("first"), engine.seeded_cases("second"))
        for variant in ("first", "second"):
            self.assertEqual(
                engine.judge(engine.INPUT, "skip", variant, header_mode="case_insensitive", trim_items=True, amount_rule="nonnegative"),
                6,
            )
            self.assertEqual(
                engine.judge(engine.INPUT, "skip", variant, header_mode="strict", trim_items=True, amount_rule="nonnegative"),
                4,
            )
            self.assertEqual(
                engine.judge(engine.INPUT, "stop", variant, header_mode="case_insensitive", trim_items=True, amount_rule="nonnegative"),
                3,
            )
            self.assertEqual(engine.judge("out/clean.csv", "skip", variant), 0)


if __name__ == "__main__":
    unittest.main()
