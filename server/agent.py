"""Versioned evidence triage, counterfactual analysis, and auditable agent trace."""

from collections import Counter

POLICY = "saakshi.evidence.v2"
REVIEW_GAP_SECONDS = 900
BRIEF_PAUSE_SECONDS = 120
WORK_EVENTS = {"workflow.mapping_changed", "workflow.validated", "workflow.batch_started", "workflow.row_validation"}


def assess(events, runtime=None, *, require_runtime=False):
    """Consume normalized events and an optional server-owned, scoped runtime observation."""
    findings = []

    def add(code, level, message):
        findings.append({"code": code, "level": level, "message": message})

    kinds = [event["kind"] for event in events]
    completions = [event for event in events if event["kind"] == "workflow.completed"]
    claimed_ids = [event.get("run_id") for event in completions]
    coverage = runtime["coverage"] if runtime else "unavailable"
    successful = set(runtime["successful_runs"]) if runtime else set()
    referenced = {run_id for run_id in claimed_ids if run_id}
    matched = referenced & successful
    missing = referenced - successful

    if missing and coverage == "complete":
        add("runner-contradiction", "flagged", "The runner observed this complete scope and has no success receipt for a claimed run.")
    elif missing:
        add("partial-corroboration", "review", "A run reference was not corroborated in the observed window.")
    if runtime and None in claimed_ids:
        add("missing-run-reference", "review", "A completion has no run reference to match against the runner.")
    if any(count > 1 for run_id, count in Counter(claimed_ids).items() if run_id):
        add("reused-run-reference", "review", "Multiple completion records cite the same run. This may be duplicate delivery.")

    if not completions:
        add("completion-missing", "review", "The trace has no recorded successful completion.")
    if "capture.interrupted" in kinds:
        add("capture-gap", "review", "Part of the workflow trace was unavailable.")
    if "artifact.imported" in kinds:
        last_import = len(kinds) - 1 - kinds[::-1].index("artifact.imported")
        if not WORK_EVENTS.intersection(kinds[last_import + 1:]):
            add("contribution-unclear", "review", "The trace does not show a contribution after importing an existing artifact.")
    if completions:
        last_completion = len(kinds) - 1 - kinds[::-1].index("workflow.completed")
        if "workflow.error" in kinds[last_completion + 1:]:
            add("outcome-conflict", "review", "An error follows the last completion without a recorded resolution.")
        if not matched and not WORK_EVENTS.intersection(kinds[:last_completion]):
            add("work-unobserved", "review", "Completion was recorded without an observed work step or a matching runner receipt.")

    check_intervals(events, add)
    if matched:
        add("runner-match", "info", f"The runner corroborates {len(matched)} referenced run(s).")
    if not runtime:
        add("runner-unavailable", "review" if require_runtime else "info",
            "There is no runner receipt covering this session.")

    flag = next((item for item in findings if item["level"] == "flagged"), None)
    review = next((item for item in findings if item["level"] == "review"), None)
    blocking = flag or review
    if blocking:
        status = blocking["level"]
        reason = blocking["message"]
    else:
        status = "clear"
        reason = "The trace qualifies for a scoped test. No source conflict was found in the checks performed."
    return {
        "status": status,
        "reason": reason,
        "policy": POLICY,
        "coverage": coverage,
        "action": {"clear": "plan_test", "review": "request_review", "flagged": "hold_claim"}[status],
        "findings": findings,
    }


def check_intervals(events, add):
    seen_codes = set()

    def add_once(code, level, message):
        if code not in seen_codes:
            seen_codes.add(code)
            add(code, level, message)

    for before, after in zip(events, events[1:]):
        start, end = before.get("elapsed_seconds"), after.get("elapsed_seconds")
        if start is None or end is None:
            continue
        kind = before["kind"]
        gap = end - start
        if gap < 0:
            add_once("timeline-conflict", "review", "An event goes backwards in the session timeline.")
            continue
        if kind == "session.break_excluded" and after["kind"] == "session.resumed":
            continue
        if kind == "session.idle":
            if after["kind"] == "session.resumed" and gap <= BRIEF_PAUSE_SECONDS:
                continue
            add_once("idle-unresolved", "review", "An idle interval lacks a brief resume or an explicit excluded break.")
            continue
        if gap >= REVIEW_GAP_SECONDS:
            add_once("unaccounted-interval", "review", "There is a long interval without recorded work or an explicit break.")
    if events and events[-1]["kind"] == "session.idle":
        add_once("idle-unresolved", "review", "The trace ends idle without a recorded resume.")


COUNTERFACTUAL_MAP = {
    "runner-contradiction": {
        "target_status": "clear",
        "change_needed": "Provide signed runner receipts for every claimed run ID under complete scope coverage (or downgrade coverage to partial to route to review instead of holding).",
    },
    "partial-corroboration": {
        "target_status": "clear",
        "change_needed": "Expand runner coverage to complete and supply matching execution receipts for the unobserved run references.",
    },
    "missing-run-reference": {
        "target_status": "clear",
        "change_needed": "Attach a unique run_id to every workflow.completed event matching a successful runner receipt.",
    },
    "reused-run-reference": {
        "target_status": "clear",
        "change_needed": "Confirm whether duplicate delivery occurred, or emit distinct run IDs for separate executions.",
    },
    "idle-unresolved": {
        "target_status": "clear",
        "change_needed": "Record an explicit session.break_excluded + session.resumed boundary (or have a reviewer exclude the idle interval before testing).",
    },
    "unaccounted-interval": {
        "target_status": "clear",
        "change_needed": "Document the gap with a break boundary or intermediate workflow events.",
    },
    "capture-gap": {
        "target_status": "clear",
        "change_needed": "Re-run with uninterrupted event capture covering the workflow steps.",
    },
    "contribution-unclear": {
        "target_status": "clear",
        "change_needed": "Record observable repair, validation, or batch steps after importing the external artifact.",
    },
    "outcome-conflict": {
        "target_status": "clear",
        "change_needed": "Append a successful retry and completion after the trailing error event.",
    },
    "work-unobserved": {
        "target_status": "clear",
        "change_needed": "Supply either a matching runner receipt or observed workflow steps prior to completion.",
    },
    "completion-missing": {
        "target_status": "clear",
        "change_needed": "Record at least one workflow.completed event backed by execution evidence.",
    },
    "timeline-conflict": {
        "target_status": "clear",
        "change_needed": "Correct out-of-order event timestamps from a monotonic clock source.",
    },
    "runner-unavailable": {
        "target_status": "clear",
        "change_needed": "Restore the local runner process so completions can be independently corroborated.",
    },
}


def compute_counterfactuals(assessment):
    """Explain the minimum evidence change required to alter the current triage decision."""
    blocking = [item for item in assessment["findings"] if item["level"] in ("flagged", "review")]
    if not blocking:
        return [{
            "finding": "runner-match",
            "target_status": "flagged",
            "change_needed": "If a claimed run ID lacked a receipt under complete runner coverage, this session would be held instead of cleared.",
        }]
    result = []
    for item in blocking:
        guidance = COUNTERFACTUAL_MAP.get(item["code"])
        if guidance:
            result.append({"finding": item["code"], **guidance})
    return result


def build_reviewer_dossier(events, assessment, decision=None):
    """Build a structured, redacted dossier for a human reviewer or recruiter."""
    status = assessment["status"]
    findings = assessment["findings"]
    blocking = [item for item in findings if item["level"] in ("flagged", "review")]
    counterfactuals = compute_counterfactuals(assessment)
    risk = {"clear": "low", "review": "medium", "flagged": "high"}[status]
    if status == "clear":
        next_step = f"Proceed with the scoped {decision['winner']} repair challenge." if decision else "Request review because no executable test matched."
        question = "Does the candidate pass all 6 hidden cases of the assigned repair workflow without disclosing source files?"
    elif status == "review":
        next_step = "Human reviewer decides whether to exclude ambiguous intervals and test skill, or issue an assessment with no skill award."
        question = "Can the candidate explain the flagged gap, missing reference, or unattributed artifact before entering the repair test?"
    else:
        next_step = "Hold the skill claim. Issue a signed assessment recording the runner contradiction with no skill award unless new receipts arrive."
        question = "Were the claimed run IDs executed in a different environment outside the observed local runner scope?"
    return {
        "risk_level": risk,
        "recommended_action": next_step,
        "reviewer_question": question,
        "event_count": len(events),
        "blocking_codes": [item["code"] for item in blocking],
        "counterfactuals": counterfactuals,
        "limits": [
            "Cannot verify real-world identity or original authorship.",
            "Cannot detect off-runner work or assistance outside the observed scope.",
            "Deterministic triage reflects policy rules, never a hiring verdict or fraud finding.",
        ],
    }


def build_agent_steps(events, evidence_intact, assessment, decision=None, brief_meta=None):
    """Return an auditable multi-step tool trace for the Studio Agent panel."""
    runner_info = assessment.get("runner")
    runner_state = "ok" if runner_info and runner_info["succeeded"] > 0 else (
        "blocked" if assessment["status"] == "flagged" else "warn"
    )
    policy_state = {"clear": "ok", "review": "warn", "flagged": "blocked"}[assessment["status"]]
    counterfactuals = compute_counterfactuals(assessment)
    steps = [
        {
            "tool": "verify_chain",
            "label": "Hash chain integrity",
            "status": "ok" if evidence_intact else "blocked",
            "summary": f"{len(events)} append-only SHA-256 linked events verified." if evidence_intact else "Chain integrity check failed.",
        },
        {
            "tool": "corroborate_runner",
            "label": "Local runner receipt",
            "status": runner_state,
            "summary": (
                f"{runner_info['succeeded']}/{runner_info['attempted']} brokered jobs succeeded ({assessment['coverage']} scope)."
                if runner_info else f"Runner coverage: {assessment['coverage']}."
            ),
        },
        {
            "tool": "evaluate_policy",
            "label": "Evidence policy triage",
            "status": policy_state,
            "summary": f"{assessment['policy']} -> {assessment['status']} ({assessment['action']}).",
        },
        {
            "tool": "compute_counterfactuals",
            "label": "Decision counterfactuals",
            "status": "ok",
            "summary": f"{len(counterfactuals)} evidence condition(s) computed that would change the decision.",
        },
        {
            "tool": "plan_probe",
            "label": "Active skill probe planner",
            "status": "ok" if decision else "warn",
            "summary": (
                f"Ranked {len(decision['claims'])} claim(s); selected {decision['winner']} ({decision['probe']['suite']})."
                if decision else "Probe deferred until evidence clears review."
            ),
        },
    ]
    if brief_meta:
        steps.append({
            "tool": "draft_brief",
            "label": "Grounded reviewer brief",
            "status": "ok" if not brief_meta.get("guardrail_fallback") else "warn",
            "summary": (
                f"Generated by {brief_meta['provider']} (redacted input, guardrail passed)."
                if brief_meta.get("llm_used") and not brief_meta.get("guardrail_fallback")
                else "Generated by deterministic grounded engine (no unverified LLM text)."
            ),
        })
    return steps
