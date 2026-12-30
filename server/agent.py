"""Versioned evidence triage. Only covered source contradictions trigger a flag."""

from collections import Counter

POLICY = "saakshi.evidence.v2"
REVIEW_GAP_SECONDS = 900
BRIEF_PAUSE_SECONDS = 120
WORK_EVENTS = {"workflow.mapping_changed", "workflow.validated", "workflow.batch_started"}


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
    if "artifact.imported" in kinds and not WORK_EVENTS.intersection(kinds):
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
    for before, after in zip(events, events[1:]):
        start, end = before.get("elapsed_seconds"), after.get("elapsed_seconds")
        if start is None or end is None:
            continue
        kind = before["kind"]
        gap = end - start
        if gap < 0:
            add("timeline-conflict", "review", "An event goes backwards in the session timeline.")
            return
        if kind == "session.break_excluded" and after["kind"] == "session.resumed":
            continue
        if kind == "session.idle":
            if after["kind"] == "session.resumed" and gap <= BRIEF_PAUSE_SECONDS:
                continue
            add("idle-unresolved", "review", "An idle interval lacks a brief resume or an explicit excluded break.")
            return
        if gap >= REVIEW_GAP_SECONDS:
            add("unaccounted-interval", "review", "There is a long interval without recorded work or an explicit break.")
            return
    if events and events[-1]["kind"] == "session.idle":
        add("idle-unresolved", "review", "The trace ends idle without a recorded resume.")
