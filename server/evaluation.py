"""Compare the versioned evidence policy with the original detector."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import agent
from .engine import assess_v1, digest
from .runner import LocalRunner

LABELS = ("clear", "review", "flagged")
DATA = Path(__file__).resolve().parents[1] / "data"


def score(dataset, policy, *, baseline=False, observations=None):
    matrix = {expected: dict.fromkeys(LABELS, 0) for expected in LABELS}
    rows = []
    for case in dataset["cases"]:
        events = []
        for kind, detail, elapsed_seconds, *reference in case["events"]:
            event = {"kind": kind, "detail": detail, "elapsed_seconds": elapsed_seconds}
            if reference:
                event["run_id"] = reference[0]
            events.append(event)
        observation = observations.get(case["id"]) if observations is not None else None
        runtime = (observation["runtime"] if observation else None) if observations is not None else case.get("runtime")
        decision = assess_v1(events) if baseline else agent.assess(events, runtime, require_runtime=observations is not None)
        expected, result = case["expected"], decision["status"]
        matrix[expected][result] += 1
        row = {
            "id": case["id"], "title": case["title"], "expected": expected, "result": result,
            "rationale": case["rationale"], "agent_reason": decision["reason"],
        }
        if observation:
            row["runner"] = {
                "coverage": runtime["coverage"],
                "attempted": len(runtime["outcomes"]),
                "succeeded": len(runtime["successful_runs"]),
            }
        rows.append(row)

    return {
        "version": dataset["version"], "policy": policy,
        "correct": sum(matrix[label][label] for label in LABELS),
        "total": len(rows),
        "false_positives": matrix["clear"]["review"] + matrix["clear"]["flagged"],
        "clean_total": sum(matrix["clear"].values()),
        "flagged_correct": matrix["flagged"]["flagged"],
        "scripted_to_review": matrix["flagged"]["review"],
        "scripted_cleared": matrix["flagged"]["clear"],
        "scripted_total": sum(matrix["flagged"].values()),
        "review_cleared": matrix["review"]["clear"],
        "matrix": matrix,
        "rows": rows,
    }


def evaluate(runner):
    regression = json.loads((DATA / "held-out-v1.json").read_text(encoding="utf-8"))
    held_out = json.loads((DATA / "held-out-v2.json").read_text(encoding="utf-8"))
    local = json.loads((DATA / "local-runner-v3.json").read_text(encoding="utf-8"))
    executable = [case for case in local["cases"] if case["jobs"] is not None]
    observations = runner.observe_many([
        {"head": digest(case["events"]), "jobs": case["jobs"], "coverage": case.get("coverage", "complete")}
        for case in executable
    ])
    by_id = {case["id"]: observation for case, observation in zip(executable, observations)}
    return {
        **score(local, "saakshi.local-runner.v3", observations=by_id),
        "baseline": score(local, "saakshi.evidence.v2-trace-only"),
        "simulated_reference": score(held_out, agent.POLICY),
        "regression": score(regression, agent.POLICY),
        "previous_baseline": score(regression, "saakshi.evidence.v1", baseline=True),
    }


if __name__ == "__main__":
    with TemporaryDirectory(prefix="saakshi-evaluation-") as directory:
        print(json.dumps(evaluate(LocalRunner(directory)), indent=2))
