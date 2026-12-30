import unittest
from tempfile import TemporaryDirectory

from server.agent import assess
from server.runner import LocalRunner, RunnerUnavailable


class LocalRunnerTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.runner = LocalRunner(directory.name)
        self.head = "a" * 64

    def test_executes_csv_and_records_distinct_failures(self):
        observation = self.runner.observe(self.head, [
            ["normal", "valid"], ["empty", "empty-output"],
            ["missing", "missing-input"], ["schema", "bad-header"],
        ])
        runtime = observation["runtime"]
        self.assertEqual(runtime["successful_runs"], ["empty", "normal"])
        self.assertEqual(runtime["outcomes"]["normal"]["rows"], 2)
        self.assertEqual(runtime["outcomes"]["empty"]["rows"], 0)
        self.assertEqual(runtime["outcomes"]["missing"]["failure"], "input-missing")
        self.assertEqual(runtime["outcomes"]["schema"]["failure"], "invalid-csv")
        self.assertEqual(self.runner.verify(observation, self.head)["attempted"], 4)

    def test_receipt_cannot_be_reused_for_different_evidence(self):
        observation = self.runner.observe(self.head, [["real", "valid"]])
        with self.assertRaises(RunnerUnavailable):
            self.runner.verify(observation, "b" * 64)
        observation["runtime"]["successful_runs"].append("invented")
        with self.assertRaises(RunnerUnavailable):
            self.runner.verify(observation, self.head)

    def test_empty_scope_and_unavailable_runner_have_different_decisions(self):
        events = [{"kind": "workflow.completed", "run_id": "unseen"}]
        complete = self.runner.observe(self.head, [])["runtime"]
        self.assertEqual(assess(events, complete, require_runtime=True)["status"], "flagged")
        self.assertEqual(assess(events, require_runtime=True)["status"], "review")


if __name__ == "__main__":
    unittest.main()
