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
            {"kind": "workflow.completed"},
        ]
        self.assertIsNone(engine.decide(credible[::-1]))
        self.assertEqual(engine.decide(credible)["probe"]["suite"], engine.SUITE)
        self.assertEqual([claim["skill"] for claim in engine.decide(credible)["claims"]], ["csv-repair"])

    def test_judge_checks_independent_variants_and_detects_partial_repairs(self):
        self.assertNotEqual(engine.seeded_cases("first"), engine.seeded_cases("second"))
        for variant in ("first", "second"):
            self.assertEqual(engine.judge(engine.INPUT, "skip", variant), 4)
            self.assertEqual(engine.judge(engine.INPUT, "stop", variant), 2)
            self.assertEqual(engine.judge("out/clean.csv", "skip", variant), 0)


if __name__ == "__main__":
    unittest.main()
