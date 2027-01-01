"""Deterministic evidence capture, claim ranking and a confined CSV runner."""

import hashlib
import json
import random
import secrets
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .agent import assess
from .workflow import PREVIEW_SAMPLE, normalize

EVENTS = (
    ("workflow.opened", "Sales import opened"),
    ("workflow.error", "Input mapping failed"),
    ("workflow.mapping_changed", "Input mapping restored"),
    ("workflow.row_validation", "Checked invalid rows and amount bounds"),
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
SUITE = "csv-repair.v3"
HEADER_MODES = ("strict", "case_insensitive", "remap_sku")
AMOUNT_RULES = ("nonnegative", "positive", "allow_negative")
CASES = (
    ("item,amount\nPen,12\nBook,3", [("Pen", 12), ("Book", 3)]),
    ("item,amount\n Cable , 25 \n", [("Cable", 25)]),
    ("item,amount\nBroken,n/a\nStand,7", [("Stand", 7)]),
    ("item,amount\nNegative,-1\nFree,0\n,9", [("Free", 0)]),
    ("Item , Amount\nPad,14\nLamp,6", [("Pad", 14), ("Lamp", 6)]),
    (" item , amount \n  Tape  , 19 \nBad,err\nZero,0\n,-5", [("Tape", 19), ("Zero", 0)]),
)
EXPECTED_REPAIR = {
    "input_path": INPUT,
    "header_mode": "case_insensitive",
    "trim_items": True,
    "row_policy": "skip",
    "amount_rule": "nonnegative",
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def capture(connection, session_id, persona="genuine"):
    previous = "0" * 64
    elapsed = (0, 15, 42, 64, 86, 98) if persona != "scripted" else tuple(range(8))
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
    if persona == "scripted":
        return []
    completion_seq = next(
        sequence for sequence, (kind, _) in enumerate(PERSONAS[persona], start=1) if kind == "workflow.completed"
    )
    return [[f"demo-run-{completion_seq}", "valid"]]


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
        "version": "3", "winner": chosen["skill"], "claims": claims,
        "reason": "The trace shows an error, a mapping change, row validation, and a later completion. The agent ranked eligible claims and selected a multi-setting repair challenge with 216 configurations.",
        "probe": {
            "template": "csv-input",
            "suite": SUITE,
            "checks": [
                "Input selection",
                "Header normalization",
                "Whitespace trimming",
                "Invalid row isolation",
                "Amount boundary rules",
            ],
        },
    }


def challenge(session_id):
    stale_paths = ("archive/sales.csv", "imports/sales.csv")
    broken = stale_paths[int(digest(session_id), 16) % len(stale_paths)]
    other_stale = stale_paths[1 - stale_paths.index(broken)]
    return {
        "broken_path": broken,
        "available_path": INPUT,
        "options": [broken, INPUT, "out/clean.csv", other_stale],
        "header_modes": list(HEADER_MODES),
        "amount_rules": list(AMOUNT_RULES),
        "total": len(CASES),
        "max_attempts": 5,
        "combinations": 4 * len(HEADER_MODES) * 2 * 3 * len(AMOUNT_RULES),
        "variant": secrets.token_hex(8),
        "suite": SUITE,
        "preview_sample": PREVIEW_SAMPLE,
    }


def run_workflow(
    files,
    input_path,
    row_policy,
    *,
    header_mode="strict",
    trim_items=True,
    amount_rule="nonnegative",
):
    """Run against a virtual read-only input mapping and return an in-memory output."""
    if input_path not in files:
        raise ValueError("Input is missing")
    return normalize(
        files[input_path],
        row_policy,
        header_mode=header_mode,
        trim_items=trim_items,
        amount_rule=amount_rule,
    )


def preview_repair(input_path, header_mode, trim_items, row_policy, amount_rule):
    """Run the candidate's typed pipeline settings on the visible synthetic preview sample."""
    try:
        rows = run_workflow(
            {INPUT: PREVIEW_SAMPLE},
            input_path,
            row_policy,
            header_mode=header_mode,
            trim_items=trim_items,
            amount_rule=amount_rule,
        )
        return {"ok": True, "rows": [[item, amount] for item, amount in rows], "error": None}
    except ValueError as error:
        return {"ok": False, "rows": [], "error": str(error)}


def seeded_cases(variant):
    rng = random.Random(variant)
    tag = str(rng.randint(1000, 9999))
    a, b, c, d, e, f, g = (rng.randint(1, 900) for _ in range(7))
    return (
        (f"item,amount\nPen {tag},{a}\nBook,{b}", [(f"Pen {tag}", a), ("Book", b)]),
        (f'item,amount\n" Cable, {tag} ", {c} \n', [(f"Cable, {tag}", c)]),
        (f"item,amount\nBroken,n/a\nStand,{d}", [("Stand", d)]),
        ("item,amount\nNegative,-1\nFree,0\n,9", [("Free", 0)]),
        (f"Item , Amount\nPad {tag},{e}\nLamp,{f}", [(f"Pad {tag}", e), ("Lamp", f)]),
        (f" item , amount \n  Tape  , {g} \nBad,err\nZero,0\n,-5", [(f"Tape", g), ("Zero", 0)]),
    )


def judge(
    input_path,
    row_policy,
    variant=None,
    *,
    header_mode="strict",
    trim_items=True,
    amount_rule="nonnegative",
):
    passed = 0
    for source, expected in seeded_cases(variant) if variant else CASES:
        try:
            actual = run_workflow(
                {INPUT: source},
                input_path,
                row_policy,
                header_mode=header_mode,
                trim_items=trim_items,
                amount_rule=amount_rule,
            )
            if actual == expected:
                passed += 1
        except ValueError:
            continue
    return passed


def diagnose_repair(
    input_path,
    row_policy,
    variant=None,
    *,
    header_mode="strict",
    trim_items=True,
    amount_rule="nonnegative",
):
    """Score the repair against hidden cases and return abstract, non-leaking failure categories."""
    passed = judge(
        input_path,
        row_policy,
        variant,
        header_mode=header_mode,
        trim_items=trim_items,
        amount_rule=amount_rule,
    )
    total = len(CASES)
    categories = []
    if input_path != INPUT:
        categories.append("missing-input")
    if header_mode != "case_insensitive":
        categories.append("header-mismatch")
    if not trim_items:
        categories.append("whitespace-untrimmed")
    if row_policy != "skip":
        categories.append("invalid-row-handling")
    if amount_rule != "nonnegative":
        categories.append("amount-boundary")

    hint_map = {
        "missing-input": "The pipeline could not locate the active CSV source path. Check which input file exists in the workspace.",
        "header-mismatch": "Some incoming CSV headers differ in capitalization or surrounding spaces.",
        "whitespace-untrimmed": "Item names or amounts still carry stray leading or trailing spaces in output rows.",
        "invalid-row-handling": "Malformed or blank rows should be isolated rather than halting the run or leaking through.",
        "amount-boundary": "Check how zero-cost valid rows and negative values should be treated under the contract.",
    }
    hint = hint_map[categories[0]] if categories else "All hidden test cases passed under the pipeline contract."
    return {
        "passed": passed,
        "total": total,
        "accepted": passed == total,
        "failed_categories": categories,
        "hint": hint,
    }
