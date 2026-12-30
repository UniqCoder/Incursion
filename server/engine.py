"""Deterministic evidence capture, claim ranking and a confined CSV runner."""

import hashlib
import json
import random
import secrets
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .agent import assess
from .workflow import normalize

EVENTS = (
    ("workflow.opened", "Sales import opened"),
    ("workflow.error", "Input mapping failed"),
    ("workflow.mapping_changed", "Input mapping restored"),
    ("workflow.completed", "Clean output generated"),
)
PERSONAS = {
    "genuine": EVENTS,
    "padded": EVENTS + (("session.idle", "Long idle interval recorded"),),
    "scripted": (("workflow.completed", "Repeated identical completion"),) * 8,
}
IDENTITIES = {
    "genuine": ("Demo Candidate A", "Example College A"),
    "padded": ("Demo Candidate B", "Example College B"),
    "scripted": ("Demo Candidate C", "Example College C"),
}
RULES = yaml.safe_load(Path(__file__).with_name("rules.yml").read_text())["rules"]
INPUT = "incoming/sales.csv"
SUITE = "csv-repair.v2"
CASES = (
    ("item,amount\nPen,12\nBook,3", [("Pen", 12), ("Book", 3)]),
    ("item,amount\n Cable , 25 \n", [("Cable", 25)]),
    ("item,amount\nBroken,n/a\nStand,7", [("Stand", 7)]),
    ("item,amount\nNegative,-1\nFree,0\n,9", [("Free", 0)]),
)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def capture(connection, session_id, persona="genuine"):
    previous = "0" * 64
    elapsed = (0, 15, 46, 80, 90) if persona != "scripted" else tuple(range(8))
    for sequence, (kind, detail) in enumerate(PERSONAS[persona], start=1):
        event = dict(sequence=sequence, kind=kind, detail=detail, time=now(), previous=previous,
                     elapsed_seconds=elapsed[sequence - 1])
        if kind == "workflow.completed":
            event["run_id"] = f"demo-run-{sequence}"
        previous = digest(event)
        connection.execute(
            "INSERT INTO events VALUES (?, ?, ?, ?)",
            (session_id, sequence, canonical(event), previous),
        )


def read_evidence(connection, session_id, persona="genuine"):
    evidence = []
    previous = "0" * 64
    for sequence, payload, event_digest in connection.execute(
        "SELECT sequence, payload, digest FROM events WHERE session_id = ? ORDER BY sequence",
        (session_id,),
    ):
        event = json.loads(payload)
        if (
            sequence != len(evidence) + 1 or sequence != event["sequence"]
            or event["previous"] != previous or digest(event) != event_digest
        ):
            return evidence, False
        evidence.append(dict(event, digest=event_digest))
        previous = event_digest
    return evidence, len(evidence) == len(PERSONAS[persona])


def assess_v1(events):
    observations = [(event["kind"], event["detail"]) for event in events]
    if observations and len(observations) >= 6 and len(set(observations)) == 1:
        return {"status": "flagged", "reason": "Repeated identical completions have no intervening workflow steps."}
    if any(kind == "session.idle" for kind, _ in observations):
        return {"status": "review", "reason": "A long idle interval may inflate the recorded session."}
    return {"status": "clear", "reason": "The workflow shows varied activity, including an error and its repair."}


def demo_jobs(persona):
    """The scripted fixture claims work without dispatching any scoped jobs."""
    return [] if persona == "scripted" else [["demo-run-4", "valid"]]


def fixture_metrics(runner):
    expected = {"genuine": "clear", "padded": "review", "scripted": "flagged"}
    rows = []
    traces = {
        persona: [
            dict(kind=kind, detail=detail, **({"run_id": f"demo-run-{sequence}"} if kind == "workflow.completed" else {}))
            for sequence, (kind, detail) in enumerate(fixture, start=1)
        ]
        for persona, fixture in PERSONAS.items()
    }
    observations = runner.observe_many([
        {"head": digest(events), "jobs": demo_jobs(persona), "coverage": "complete"}
        for persona, events in traces.items()
    ])
    for (persona, events), observation in zip(traces.items(), observations):
        result = assess(events, observation["runtime"])["status"]
        rows.append({"persona": persona, "expected": expected[persona], "result": result})
    return {
        "correct": sum(row["expected"] == row["result"] for row in rows),
        "total": len(rows),
        "false_positives": sum(row["expected"] == "clear" and row["result"] != "clear" for row in rows),
        "clean_total": sum(row["expected"] == "clear" for row in rows),
        "rows": rows,
    }


def decide(evidence):
    kinds = {event["kind"] for event in evidence}
    claims = []
    for rule in RULES:
        if not set(rule["events"]) <= kinds:
            continue
        remaining = iter(event["kind"] for event in evidence)
        if not all(kind in remaining for kind in rule["events"]):
            continue
        alpha, beta = rule["prior"]
        alpha += len(rule["events"])
        uncertainty = 12 * alpha * beta / ((alpha + beta) ** 2 * (alpha + beta + 1))
        claims.append({
            "skill": rule["id"], "importance": rule["importance"],
            "uncertainty": round(uncertainty, 4),
            "priority": round(rule["importance"] * uncertainty, 4),
            "template": rule.get("challenge"),
        })
    claims.sort(key=lambda claim: (-claim["priority"], claim["skill"]))
    chosen = next((claim for claim in claims if claim["template"] == "csv-input"), None)
    if chosen is None:
        return None
    return {
        "version": "2", "winner": chosen["skill"], "claims": claims,
        "reason": "The trace shows an error, a mapping change, and a later completion. The agent selected a repair that tests whether the candidate can reproduce that capability.",
        "probe": {"template": "csv-input", "suite": SUITE, "checks": ["Input selection", "Valid row retention", "Invalid row isolation"]},
    }


def challenge(session_id):
    stale_paths = ("archive/sales.csv", "imports/sales.csv")
    broken = stale_paths[int(digest(session_id), 16) % len(stale_paths)]
    return {
        "broken_path": broken, "available_path": INPUT,
        "options": [broken, INPUT, "out/clean.csv"], "total": len(CASES), "max_attempts": 5,
        "variant": secrets.token_hex(8), "suite": SUITE,
    }


def run_workflow(files, input_path, row_policy):
    """Run against a virtual read-only input mapping and return an in-memory output."""
    if input_path not in files:
        raise ValueError("Input is missing")
    return normalize(files[input_path], row_policy)


def seeded_cases(variant):
    rng = random.Random(variant)
    tag = str(rng.randint(1000, 9999))
    first, second, third, fourth = (rng.randint(1, 900) for _ in range(4))
    return (
        (f"item,amount\nPen {tag},{first}\nBook,{second}", [(f"Pen {tag}", first), ("Book", second)]),
        (f'item,amount\n" Cable, {tag} ", {third} \n', [(f"Cable, {tag}", third)]),
        (f"item,amount\nBroken,n/a\nStand,{fourth}", [("Stand", fourth)]),
        ("item,amount\nNegative,-1\nFree,0\n,9", [("Free", 0)]),
    )


def judge(input_path, row_policy, variant=None):
    passed = 0
    for source, expected in seeded_cases(variant) if variant else CASES:
        try:
            if run_workflow({INPUT: source}, input_path, row_policy) == expected:
                passed += 1
        except ValueError:
            continue
    return passed
