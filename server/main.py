"""Local demo service. Candidate session IDs are local bearer capabilities."""

import base64
import json
import os
import secrets
import sqlite3
from collections import OrderedDict
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import monotonic
from typing import Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from . import engine, llm
from .agent import POLICY, build_agent_steps, build_reviewer_dossier, compute_counterfactuals
from .evaluation import evaluate
from .runner import LocalRunner, RunnerUnavailable

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("SAAKSHI_DATA", ROOT / ".saakshi"))
PUBLIC_ORIGIN = os.environ.get("SAAKSHI_ORIGIN", "").rstrip("/")
WRITE_WINDOW = 60
WRITE_LIMIT = 45
MAX_BUCKETS = 2048
STATIC_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; object-src 'none'; base-uri 'self'; "
    "form-action 'self'; frame-ancestors 'none'"
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, snapshot TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
  session_id TEXT NOT NULL REFERENCES sessions(id),
  sequence INTEGER NOT NULL, payload BLOB NOT NULL, digest TEXT NOT NULL,
  PRIMARY KEY(session_id, sequence)
);
CREATE TABLE IF NOT EXISTS cards (
  id TEXT PRIMARY KEY, envelope TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS keys (role TEXT PRIMARY KEY, secret BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS reveals (
  id TEXT PRIMARY KEY, card_id TEXT NOT NULL REFERENCES cards(id), persona TEXT NOT NULL,
  employer TEXT NOT NULL, secret_digest TEXT NOT NULL, expires TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0,
  fields TEXT NOT NULL, UNIQUE(card_id)
);
"""


@contextmanager
def db(write=False):
    connection = sqlite3.connect(DATA / "studio.sqlite3", isolation_level=None, timeout=3)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


@asynccontextmanager
async def lifespan(app):
    llm.load_dotenv()
    DATA.mkdir(parents=True, exist_ok=True)
    with db(write=True) as connection:
        for statement in SCHEMA.split(";"):
            if statement.strip():
                connection.execute(statement)
        for role in ("issuer", "witness", "judge"):
            if not connection.execute("SELECT 1 FROM keys WHERE role = ?", (role,)).fetchone():
                key = Ed25519PrivateKey.generate()
                connection.execute("INSERT INTO keys VALUES (?, ?)", (role, key.private_bytes_raw()))
    app.state.runner = LocalRunner(DATA)
    app.state.smoke = engine.fixture_metrics(app.state.runner)
    app.state.benchmark = {**evaluate(app.state.runner), "evaluated_at": engine.now()}
    app.state.write_buckets = OrderedDict()
    yield


app = FastAPI(title="Saakshi", lifespan=lifespan)


@app.exception_handler(RunnerUnavailable)
async def runner_unavailable(request: Request, error: RunnerUnavailable):
    return JSONResponse({"detail": str(error)}, status_code=503)


@app.exception_handler(sqlite3.OperationalError)
async def storage_unavailable(request: Request, error: sqlite3.OperationalError):
    return JSONResponse({"detail": "Studio storage is temporarily unavailable. Try again."}, status_code=503)


def write_allowed(client, buckets):
    current = monotonic()
    while buckets and next(iter(buckets.values()))[0] + WRITE_WINDOW <= current:
        buckets.popitem(last=False)
    if client not in buckets:
        if len(buckets) >= MAX_BUCKETS:
            return False
        buckets[client] = (current, 1)
        return True
    started, count = buckets[client]
    if count >= WRITE_LIMIT:
        return False
    buckets[client] = (started, count + 1)
    return True


@app.middleware("http")
async def private_api(request: Request, call_next):
    api_request = request.url.path.startswith("/api/")
    if api_request and request.method == "POST":
        origin = request.headers.get("origin")
        expected_origin = PUBLIC_ORIGIN or f"{request.url.scheme}://{request.url.netloc}"
        if request.headers.get("sec-fetch-site") not in (None, "same-origin", "none") or (
            origin is not None and origin != expected_origin
        ):
            return JSONResponse({"detail": "Use the Studio origin for session actions."}, status_code=403,
                                headers={"Cache-Control": "no-store"})
        client = request.client.host if request.client else "unknown"
        if not write_allowed(client, request.app.state.write_buckets):
            return JSONResponse({"detail": "Too many changes in a short time. Try again in a minute."},
                                status_code=429, headers={"Retry-After": str(WRITE_WINDOW), "Cache-Control": "no-store"})
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if api_request:
        response.headers["Cache-Control"] = "no-store"
    return response


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Consent(Body):
    consent: StrictBool
    persona: Literal["genuine", "padded", "scripted"] = "genuine"

    @field_validator("consent")
    @classmethod
    def affirmative_consent(cls, value):
        if not value:
            raise ValueError("Consent must be granted before a session starts.")
        return value


class Repair(Body):
    attempt_id: str = Field(pattern=r"^[a-f0-9-]{36}$")
    input_path: str = Field(max_length=80)
    row_policy: Literal["skip", "keep", "stop"]
    header_mode: Literal["strict", "case_insensitive", "remap_sku"] = "strict"
    trim_items: StrictBool = True
    amount_rule: Literal["nonnegative", "positive", "allow_negative"] = "nonnegative"


class PreviewRepair(Body):
    input_path: str = Field(max_length=80)
    row_policy: Literal["skip", "keep", "stop"]
    header_mode: Literal["strict", "case_insensitive", "remap_sku"] = "strict"
    trim_items: StrictBool = True
    amount_rule: Literal["nonnegative", "positive", "allow_negative"] = "nonnegative"


class AskAgent(Body):
    question: str = Field(min_length=1, max_length=300)
    language: Literal["en", "mr", "hi"] = "en"


class Issue(Body):
    include_inferred: bool


class Review(Body):
    outcome: Literal["continue", "insufficient"]


class Invite(Body):
    employer: Literal["Example Employer A", "Example Employer B"]
    fields: list[Literal["name", "college"]] = Field(min_length=1, max_length=2)


class Redeem(Body):
    code: str = Field(pattern=r"^[A-Za-z0-9_-]{22}$")


def load_session(connection, session_id):
    row = connection.execute("SELECT snapshot FROM sessions WHERE id = ?", (session_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Session expired or unavailable.")
    return json.loads(row[0])


def save_session(connection, session):
    connection.execute("UPDATE sessions SET snapshot = ? WHERE id = ?", (json.dumps(session), session["id"]))


def present(connection, session):
    events, intact = engine.read_evidence(connection, session["id"], session.get("persona", "genuine"))
    public_fields = {name: value for name, value in session.items()
                     if name not in ("submissions", "witness", "runtime", "runner_receipt", "judge_receipt")}
    if session["challenge"]:
        public_fields["challenge"] = {name: value for name, value in session["challenge"].items() if name != "variant"}
    assessment = session.get("assessment")
    decision = session.get("decision")
    if assessment:
        counterfactuals = compute_counterfactuals(assessment)
        dossier = build_reviewer_dossier(events, assessment, decision)
        brief = session.get("brief")
        agent_steps = build_agent_steps(events, intact, assessment, decision, brief)
    else:
        counterfactuals = []
        dossier = None
        brief = None
        agent_steps = []
    return {
        **public_fields,
        "events": events,
        "evidence_intact": intact,
        "agent_steps": agent_steps,
        "counterfactuals": counterfactuals,
        "dossier": dossier,
        "brief": brief,
        "llm_status": llm.detect_provider(),
    }


def require_evidence(connection, session):
    evidence, intact = engine.read_evidence(connection, session["id"], session.get("persona", "genuine"))
    if not intact:
        raise HTTPException(409, "The session evidence is incomplete or inconsistent. Start a new session.")
    return evidence


def key(connection, role):
    secret, = connection.execute("SELECT secret FROM keys WHERE role = ?", (role,)).fetchone()
    return Ed25519PrivateKey.from_private_bytes(secret)


def encode(raw):
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def envelope(connection, role, document):
    payload = engine.canonical(document)
    return {"kid": f"demo-{role}-v1", "payload": encode(payload), "signature": encode(key(connection, role).sign(payload))}


def signed_payload(connection, role, receipt):
    payload = base64.urlsafe_b64decode(receipt["payload"] + "===")
    signature = base64.urlsafe_b64decode(receipt["signature"] + "===")
    try:
        key(connection, role).public_key().verify(signature, payload)
    except InvalidSignature as error:
        raise HTTPException(409, f"The {role} receipt could not be verified.") from error
    return json.loads(payload)


def witnessed_evidence(connection, session):
    evidence = require_evidence(connection, session)
    receipt = signed_payload(connection, "witness", session["witness"])
    if receipt["head"] != evidence[-1]["digest"]:
        raise HTTPException(409, "The evidence does not match the witness receipt.")
    if session.get("runtime") and receipt.get("runtime_digest") != engine.digest(session["runtime"]):
        raise HTTPException(409, "The runtime observations do not match the witness receipt.")
    if session.get("runner_receipt"):
        app.state.runner.verify({"receipt": session["runner_receipt"], "runtime": session["runtime"]}, receipt["head"])
    return evidence


@app.post("/api/sessions", status_code=201)
def consent(body: Consent):
    session_id = secrets.token_urlsafe(24)
    session = {
        "id": session_id, "stage": "capture", "consented_at": engine.now(), "attempts": 0,
        "decision": None, "challenge": None, "verdict": None, "card_id": None,
        "include_inferred": None, "revoked": False, "submissions": {},
        "persona": body.persona, "assessment": None, "review": None,
    }
    with db(write=True) as connection:
        connection.execute("INSERT INTO sessions VALUES (?, ?)", (session_id, json.dumps(session)))
        return present(connection, session)


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str):
    with db() as connection:
        return present(connection, load_session(connection, session_id))


@app.post("/api/sessions/{session_id}/capture")
def capture(session_id: str):
    redacted = None
    with db(write=True) as connection:
        session = load_session(connection, session_id)
        if session["stage"] == "capture":
            persona = session.get("persona", "genuine")
            engine.capture(connection, session_id, persona)
            evidence = require_evidence(connection, session)
            observation = app.state.runner.observe(evidence[-1]["digest"], engine.demo_jobs(persona))
            runtime = observation["runtime"]
            assessment = engine.assess(evidence, runtime, require_runtime=True)
            assessment["runner"] = {"attempted": len(runtime["outcomes"]), "succeeded": len(runtime["successful_runs"])}
            witness = envelope(connection, "witness", {
                "schema": "saakshi.witness.v1", "head": evidence[-1]["digest"], "observed_at": engine.now(),
                "runtime_digest": engine.digest(runtime),
            })
            session.update(assessment=assessment, witness=witness, runtime=runtime, runner_receipt=observation["receipt"])
            decision = engine.decide(evidence) if assessment["action"] == "plan_test" else None
            if decision:
                session.update(stage="challenge", challenge=engine.challenge(session_id), decision=decision)
            else:
                if assessment["action"] == "plan_test":
                    assessment.update(status="review", action="request_review",
                                      reason="No registered skill test matches the observed work sequence.")
                session.update(stage="review")
            dossier = build_reviewer_dossier(evidence, assessment, decision)
            redacted = llm.redact_session_context(
                {**session, "events": evidence},
                assessment=assessment,
                decision=decision,
                dossier=dossier,
            )
            session["brief"] = llm.deterministic_brief(redacted)
            save_session(connection, session)
        if redacted is None or not llm.detect_provider()["configured"]:
            return present(connection, session)
    # A model call can take many seconds, so it must never run while a transaction is open.
    brief = llm.generate_brief(redacted)
    with db(write=True) as connection:
        session = load_session(connection, session_id)
        session["brief"] = brief
        save_session(connection, session)
        return present(connection, session)


@app.post("/api/sessions/{session_id}/review")
def review(session_id: str, body: Review):
    with db(write=True) as connection:
        session = load_session(connection, session_id)
        if session["stage"] != "review":
            raise HTTPException(409, "This session is not awaiting review.")
        evidence = witnessed_evidence(connection, session)
        if body.outcome == "continue":
            if session["assessment"]["status"] != "review":
                raise HTTPException(409, "Resolve the runner contradiction before testing a skill.")
            reviewed_events = [event for event in evidence if event["kind"] != "session.idle"]
            decision = engine.decide(reviewed_events)
            if not decision:
                raise HTTPException(409, "There is no eligible skill test for this evidence sequence.")
            session.update(stage="challenge", challenge=engine.challenge(session_id), decision=decision)
        else:
            session.update(stage="preview")
        session["review"] = body.outcome
        save_session(connection, session)
        return present(connection, session)


@app.post("/api/sessions/{session_id}/repair")
def repair(session_id: str, body: Repair):
    with db(write=True) as connection:
        session = load_session(connection, session_id)
        previous = session["submissions"].get(body.attempt_id)
        if previous is not None:
            if previous["request"] != body.model_dump():
                raise HTTPException(409, "This attempt ID is already in use.")
            return {**present(connection, session), "submission_verdict": previous["verdict"]}
        if session["stage"] != "challenge":
            raise HTTPException(409, "There is no pending repair.")
        evidence = witnessed_evidence(connection, session)
        challenge = session["challenge"]
        if challenge.get("suite") != engine.SUITE:
            raise HTTPException(409, "This challenge version has been retired. Start a new session.")
        if body.input_path not in challenge["options"]:
            raise HTTPException(422, "Choose an input from the challenge workspace.")
        if session["attempts"] >= challenge["max_attempts"]:
            raise HTTPException(409, "Attempt limit reached. Start a new session to try again.")
        verdict = engine.grade_repair(
            body.input_path,
            body.row_policy,
            challenge["variant"],
            header_mode=body.header_mode,
            trim_items=body.trim_items,
            amount_rule=body.amount_rule,
        )
        session["attempts"] += 1
        session["verdict"] = verdict
        session["submissions"][body.attempt_id] = {"request": body.model_dump(), "verdict": verdict}
        if verdict["accepted"]:
            session["judge_receipt"] = envelope(connection, "judge", {
                "schema": "saakshi.judge.v1", "head": evidence[-1]["digest"],
                "suite": challenge["suite"], "variant": challenge["variant"],
                "skill": "csv-repair", "passed": verdict["passed"], "total": verdict["total"],
            })
            session["stage"] = "preview"
        save_session(connection, session)
        return present(connection, session)


@app.post("/api/sessions/{session_id}/preview-repair")
def preview_repair(session_id: str, body: PreviewRepair):
    with db() as connection:
        session = load_session(connection, session_id)
        if session["stage"] != "challenge":
            raise HTTPException(409, "There is no active repair workspace.")
        if body.input_path not in session["challenge"]["options"]:
            raise HTTPException(422, "Choose an input from the challenge workspace.")
        return engine.preview_repair(
            session["challenge"]["preview_sample"],
            body.input_path,
            body.header_mode,
            body.trim_items,
            body.row_policy,
            body.amount_rule,
        )


@app.post("/api/sessions/{session_id}/ask")
def ask_agent(session_id: str, body: AskAgent):
    with db() as connection:
        session = load_session(connection, session_id)
        events, _ = engine.read_evidence(connection, session_id, session.get("persona", "genuine"))
        assessment = session.get("assessment")
        if not assessment:
            raise HTTPException(409, "Replay the workflow before asking the agent.")
        decision = session.get("decision")
        dossier = build_reviewer_dossier(events, assessment, decision)
        redacted = llm.redact_session_context(
            {**session, "events": events},
            assessment=assessment,
            decision=decision,
            dossier=dossier,
        )
    return llm.answer_question(body.question, redacted, language=body.language)


@app.get("/api/agent/status")
def agent_status():
    return llm.detect_provider()


@app.post("/api/sessions/{session_id}/issue")
def issue(session_id: str, body: Issue):
    with db(write=True) as connection:
        session = load_session(connection, session_id)
        if session["stage"] == "issued":
            return present(connection, session)
        if session["stage"] != "preview":
            raise HTTPException(409, "Pass the repair challenge before issuing a card.")
        evidence = witnessed_evidence(connection, session)
        card_id = secrets.token_urlsafe(18)
        issued = datetime.now(timezone.utc).replace(microsecond=0)
        verdict = session["verdict"]
        assessment_only = session.get("review") == "insufficient"
        if not assessment_only and not (verdict and verdict["accepted"]):
            raise HTTPException(409, "There is no accepted competence verdict.")
        inferred_supported = any(
            claim["skill"] == "data-cleaning" for claim in (engine.decide(evidence) or {}).get("claims", [])
        )
        disclose_inferred = body.include_inferred and inferred_supported and not assessment_only
        card = {
            "schema": "saakshi.card.v1", "id": card_id, "subject": f"Candidate {secrets.token_hex(2).upper()}",
            "source": "synthetic-saakshi-demo", "issued_at": issued.isoformat(),
            "expires_at": (issued + timedelta(days=7)).isoformat(),
            "head": evidence[-1]["digest"], "witness": session["witness"],
            "assessment": (session.get("assessment") or engine.assess(evidence))["status"],
            "review": session.get("review"),
            "tested": None if assessment_only else {"id": "csv-repair", "passed": verdict["passed"], "total": verdict["total"]},
            "observed": [] if assessment_only else ["workflow-repair"],
            "inferred": ["data-cleaning"] if disclose_inferred else [],
        }
        if session.get("runtime"):
            judge_receipt = session.get("judge_receipt")
            if not assessment_only:
                if not judge_receipt:
                    raise HTTPException(409, "A passing judge receipt is required.")
                result = signed_payload(connection, "judge", judge_receipt)
                challenge = session["challenge"]
                if result != {
                    "schema": "saakshi.judge.v1", "head": card["head"], "suite": challenge["suite"],
                    "variant": challenge["variant"], "skill": card["tested"]["id"],
                    "passed": verdict["passed"], "total": verdict["total"],
                }:
                    raise HTTPException(409, "The judge receipt does not match the issued claim.")
            card.update(schema="saakshi.card.v2", policy=POLICY,
                        runtime_digest=engine.digest(session["runtime"]), judge=judge_receipt)
            if session.get("runner_receipt"):
                card.update(schema="saakshi.card.v3", runner=session["runner_receipt"])
        signed = envelope(connection, "issuer", card)
        connection.execute("INSERT INTO cards (id, envelope) VALUES (?, ?)", (card_id, json.dumps(signed)))
        session.update(stage="issued", card_id=card_id, include_inferred=disclose_inferred)
        save_session(connection, session)
        return present(connection, session)


@app.post("/api/sessions/{session_id}/invite")
def invite(session_id: str, body: Invite):
    with db(write=True) as connection:
        session = load_session(connection, session_id)
        if session["stage"] != "issued" or session["revoked"]:
            raise HTTPException(409, "An active card is required.")
        card_id = session["card_id"]
        active_card(connection, card_id)
        existing = connection.execute("SELECT employer, used FROM reveals WHERE card_id = ?", (card_id,)).fetchone()
        if existing and (existing[0] != body.employer or existing[1]):
            raise HTTPException(409, "This card already has a disclosure assigned to one employer.")
        invite_id, code = secrets.token_urlsafe(18), secrets.token_urlsafe(16)
        expires = datetime.now(timezone.utc) + timedelta(minutes=15)
        connection.execute(
            "INSERT INTO reveals (id, card_id, persona, employer, secret_digest, expires, fields) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(card_id) DO UPDATE SET "
            "id=excluded.id, secret_digest=excluded.secret_digest, expires=excluded.expires, fields=excluded.fields",
            (invite_id, card_id, session.get("persona", "genuine"), body.employer, engine.digest(code), expires.isoformat(),
             json.dumps(list(dict.fromkeys(body.fields)))),
        )
        return {"id": invite_id, "code": code, "employer": body.employer}


def active_card(connection, card_id):
    row = connection.execute("SELECT envelope, revoked FROM cards WHERE id = ?", (card_id,)).fetchone()
    if not row or row[1]:
        raise HTTPException(410, "This card is no longer active.")
    payload = json.loads(row[0])["payload"]
    card = json.loads(base64.urlsafe_b64decode(payload + "==="))
    if datetime.fromisoformat(card["expires_at"]) <= datetime.now(timezone.utc):
        raise HTTPException(410, "This card is no longer active.")


@app.post("/api/reveals/{invite_id}")
def redeem(invite_id: str, body: Redeem):
    with db(write=True) as connection:
        row = connection.execute(
            "SELECT card_id, persona, employer, secret_digest, expires, used, fields FROM reveals WHERE id = ?", (invite_id,),
        ).fetchone()
        if not row or not secrets.compare_digest(row[3], engine.digest(body.code)):
            raise HTTPException(404, "The invitation or access code is incorrect.")
        card_id, persona, employer, _, expiry, used, fields = row
        if used or datetime.fromisoformat(expiry) <= datetime.now(timezone.utc):
            raise HTTPException(410, "This invitation expired or has already been used.")
        active_card(connection, card_id)
        connection.execute("UPDATE reveals SET used = 1 WHERE id = ?", (invite_id,))
        name, college = engine.IDENTITIES[persona]
        identity = {"name": name, "college": college}
        return {"fields": {field: identity[field] for field in json.loads(fields)}, "employer": employer, "card_id": card_id}


@app.get("/api/demo/metrics")
def metrics():
    return app.state.smoke


@app.get("/api/demo/held-out")
def held_out_metrics():
    return app.state.benchmark


@app.get("/api/health")
def health():
    with db() as connection:
        connection.execute("SELECT 1 FROM keys LIMIT 1").fetchone()
    if not app.state.runner.key_path.is_file():
        raise HTTPException(503, "The local runner is unavailable.")
    return {"status": "ready", "frontend": (ROOT / "dist" / "index.html").is_file()}


@app.post("/api/sessions/{session_id}/revoke")
def revoke(session_id: str):
    with db(write=True) as connection:
        session = load_session(connection, session_id)
        if not session["card_id"]:
            raise HTTPException(409, "Issue a card before revoking it.")
        connection.execute("UPDATE cards SET revoked = 1 WHERE id = ?", (session["card_id"],))
        session["revoked"] = True
        save_session(connection, session)
        return present(connection, session)


@app.get("/api/cards/{card_id}")
def card(card_id: str):
    with db() as connection:
        row = connection.execute("SELECT envelope FROM cards WHERE id = ?", (card_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Card unavailable.")
        return json.loads(row[0])


@app.get("/api/cards/{card_id}/status")
def status(card_id: str):
    with db() as connection:
        row = connection.execute("SELECT revoked FROM cards WHERE id = ?", (card_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Card unavailable.")
        return {"id": card_id, "status": "revoked" if row[0] else "active"}


@app.get("/api/trust")
def trust():
    with db() as connection:
        roles = {
            role: {
                "kid": f"demo-{role}-v1",
                "public_key": encode(key(connection, role).public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)),
            }
            for role in ("issuer", "witness", "judge")
        }
        return {**roles, "runner": app.state.runner.trust}


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    dist = ROOT / "dist"
    requested = (dist / path).resolve()
    if requested.is_relative_to(dist) and requested.is_file():
        if requested.name != "index.html":
            headers = {"Cache-Control": "public, max-age=31536000, immutable"} if path.startswith("assets/") else {}
            return FileResponse(requested, headers=headers)
    if path.startswith("assets/"):
        raise HTTPException(404)
    index = dist / "index.html"
    if not index.is_file():
        raise HTTPException(404, "Build the frontend or open the Vite development server.")
    return FileResponse(index, headers={"Cache-Control": "no-cache", "Content-Security-Policy": STATIC_POLICY})
