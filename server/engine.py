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
SUITE = "csv-repair.v4"
HEADER_MODES = ("strict", "case_insensitive", "remap_sku")
AMOUNT_RULES = ("nonnegative", "positive", "allow_negative")
ROW_POLICIES = ("skip", "keep", "stop")
CASE_COUNT = 6
MAX_ATTEMPTS = 3
# Each session draws one rule per setting. The candidate sees these sentences, never the setting names.
BRIEF = {
    "header_mode": {
        "strict": "Only the documented header item,amount is approved. A file whose header is written any other way must be rejected.",
        "case_insensitive": "Every store sends item and amount columns, but capital letters and stray spaces in the header vary.",
        "remap_sku": "The supplier names its columns sku and cost. Our output still needs item and amount.",
    },
    "trim_items": {
        True: "Stray spaces around item names break the stock lookup, so output names must be clean.",
        False: "Item names must match the source system character for character, including any spaces.",
    },
    "row_policy": {
        "skip": "One bad row must not hold up the rest. Leave bad rows out of the output.",
        "keep": "Finance follows up on bad rows by hand, so they must still appear in the output.",
        "stop": "A partial import is worse than none. One bad row must block the whole file.",
    },
    "amount_rule": {
        "nonnegative": "Free samples are genuine and cost 0. A negative amount is a bad row.",
        "positive": "An amount of 0 means the price is missing. Zero and negative amounts are bad rows.",
        "allow_negative": "Refunds are genuine and appear as negative amounts. Free samples at 0 are genuine too.",
    },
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


def contract(variant):
    """Derive the business rules for one challenge. The variant stays server-side until issuance."""
    rng = random.Random(f"contract:{variant}")
    return {
        "header_mode": rng.choice(HEADER_MODES),
        "trim_items": rng.choice((True, False)),
        "row_policy": rng.choice(ROW_POLICIES),
        "amount_rule": rng.choice(AMOUNT_RULES),
    }


def preview_sample(rules):
    header = {"strict": "item,amount", "case_insensitive": "Item , Amount", "remap_sku": "sku,cost"}
    return header[rules["header_mode"]] + "\n  Marker , 10 \nBad,oops\nFree,0\nNeg,-4\n,8\n"


def challenge(session_id):
    variant = secrets.token_hex(8)
    rules = contract(variant)
    stale_paths = ("archive/sales.csv", "imports/sales.csv")
    broken = stale_paths[int(digest(session_id), 16) % len(stale_paths)]
    other_stale = stale_paths[1 - stale_paths.index(broken)]
    return {
        "broken_path": broken,
        "available_path": INPUT,
        "options": [broken, INPUT, "out/clean.csv", other_stale],
        "header_modes": list(HEADER_MODES),
        "amount_rules": list(AMOUNT_RULES),
        "total": CASE_COUNT,
        "max_attempts": MAX_ATTEMPTS,
        "combinations": 4 * len(HEADER_MODES) * 2 * len(ROW_POLICIES) * len(AMOUNT_RULES),
        "brief": [BRIEF[setting][value] for setting, value in rules.items()],
        "variant": variant,
        "suite": SUITE,
        "preview_sample": preview_sample(rules),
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


def preview_repair(sample, input_path, header_mode, trim_items, row_policy, amount_rule):
    """Run the candidate's typed pipeline settings on the visible synthetic preview sample."""
    try:
        rows = run_workflow(
            {INPUT: sample},
            input_path,
            row_policy,
            header_mode=header_mode,
            trim_items=trim_items,
            amount_rule=amount_rule,
        )
        return {"ok": True, "rows": [[item, amount] for item, amount in rows], "error": None}
    except ValueError as error:
        return {"ok": False, "rows": [], "error": str(error)}


def seeded_cases(variant, rules=None):
    """Build hidden files and expected outcomes. An expected outcome of None means the file must be rejected."""
    rules = rules or contract(variant)
    rng = random.Random(variant)
    tag = str(rng.randint(1000, 9999))
    a, b, c, d, e, f, g, h = (str(rng.randint(1, 900)) for _ in range(8))
    strict, remap = rules["header_mode"] == "strict", rules["header_mode"] == "remap_sku"
    plain = "sku,cost" if remap else "item,amount"
    styled = " SKU , Cost " if remap else "Item , Amount"
    varied = plain if strict else styled
    valid_kinds = {"ok"}
    if rules["amount_rule"] != "positive":
        valid_kinds.add("zero")
    if rules["amount_rule"] == "allow_negative":
        valid_kinds.add("negative")

    mixed = [(f" Tape {tag} ", f" {g} ", "ok")]
    # A bad row would hide whether a strict or all-or-nothing contract handled the header correctly.
    if not strict and rules["row_policy"] != "stop":
        mixed += [("Bad", "err", "bad"), ("Zero", "0", "zero"), ("", "5", "bad"), ("Back", f"-{h}", "negative")]
    files = (
        (plain, [(f" Pen {tag}", a, "ok"), ("Book", b, "ok")]),
        (varied, [(f" Cable, {tag} ", f" {c} ", "ok")]),
        (plain, [("Broken", "n/a", "bad"), ("Stand ", d, "ok")]),
        (varied, [("Free", "0", "zero"), (f"Pad {tag}", e, "ok")]),
        (plain, [("Refund", f"-{h}", "negative"), ("Lamp", f, "ok")]),
        (styled, mixed),
    )

    def expected(header, rows):
        if strict and header != plain:
            return None
        output = []
        for item, amount, kind in rows:
            name = item.strip() if rules["trim_items"] else item
            if kind in valid_kinds:
                output.append((name, int(amount)))
            elif rules["row_policy"] == "stop":
                return None
            elif rules["row_policy"] == "keep":
                output.append((name, amount))
        return output

    return tuple(
        ("\n".join([header, *(f'"{item}",{amount}' for item, amount, _ in rows)]), expected(header, rows))
        for header, rows in files
    )


def judge(input_path, row_policy, variant, *, header_mode="strict", trim_items=True, amount_rule="nonnegative"):
    if input_path != INPUT:
        return 0
    passed = 0
    for source, expected in seeded_cases(variant):
        try:
            actual = run_workflow(
                {INPUT: source},
                input_path,
                row_policy,
                header_mode=header_mode,
                trim_items=trim_items,
                amount_rule=amount_rule,
            )
        except ValueError:
            actual = None
        passed += actual == expected
    return passed


def grade_repair(input_path, row_policy, variant, **settings):
    """Return pass or fail only. A case count or a named setting would let a guesser skip reading the brief."""
    accepted = judge(input_path, row_policy, variant, **settings) == CASE_COUNT
    return {
        "passed": CASE_COUNT if accepted else None,
        "total": CASE_COUNT,
        "accepted": accepted,
        "hint": (
            "All hidden cases passed." if accepted
            else "At least one hidden case failed. Compare each line of the brief with the preview before the next try."
        ),
    }
