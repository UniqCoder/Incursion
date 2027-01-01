# Saakshi · Product requirements

Incursion 2027 · Rogue Protocol RP-4 · Reconnaissance

Version 0.2 · Standalone Round 2 prototype and pilot plan

[Current agent architecture](AGENT_ARCHITECTURE.md) · [Benchmark results](EVALUATION.md) · [UI master prompt](UI_MASTER_PROMPT.md) · [Deployment](DEPLOYMENT.md)

## 1. Product and users

Saakshi turns consented workflow evidence into a privacy-first skill record. A candidate repairs a fault in a copy of their own workflow. An employer can open a card and see what the issuer signed, what the candidate demonstrated on hidden inputs, and which claims have weaker evidence.

- **Candidate** — A student who wants to demonstrate a skill without sharing their original files, name, or college.
- **Verifier** — An SME recruiter or judge who needs to see the strongest claim, result, provenance, and status in under 60 seconds.
- **Reviewer** — A future placement or assessment operator who handles uncertain evidence, disputes, and appeals.

**Judge takeaway:** An issuer signature establishes the integrity and issuer of a record. The repair exercise supplies separate evidence of competence on a defined task.

## 2. Scope and release gates

| Area | Hackathon vertical slice | Pilot increment |
| --- | --- | --- |
| Capture | Explicit consent and three standalone synthetic fixtures, persisted with SHA-256 links | Integrate approved signed event sources after inspecting their contracts |
| Decision | Versioned YAML rules and a reproducible evidence-driven priority | Calibrate on labeled sessions and expose disagreements in a reviewer queue |
| Repair | Isolated, typed mini-runner for a CSV workflow; no shell, uploaded scripts, or filesystem reads | Approved adapters for additional workflow formats and isolated execution where required |
| Judge | Six backend-only cases seeded per session, pass or fail feedback, three attempts | Fresh case pools, reviewer rubric and accessibility validation |
| Card | Pseudonymous signed JSON, optional inferred claim, QR link, one-employer invitation, English, Marathi and Hindi verifier summaries | Standards-based disclosure with holder/audience binding and nonce consumption |
| Trust | Separate demo witness key, same-origin issuer trust configuration, expiration, online revocation | Independent witness deployment, pinned trust roots, managed keys and authenticated issuance/revocation |

Success criteria for the slice:

1. Capture cannot begin without consent. Replay produces inspectable events and a reproducible agent decision.
2. The broken workflow exhibits a visible input error. The correct repair passes six cases. A faulty or unsupported repair cannot issue a card.
3. The candidate previews which claims become public. The public response contains neither original file data nor private session identifiers.
4. The verifier checks issuer and witness signatures, digest binding, expiry and live status. Corrupt, revoked, expired and unavailable checks are distinct from successful verification.
5. Returning to the candidate workspace restores progress. A failed exercise offers actionable retry feedback within its attempt limit.
6. Keyboard-only users can complete the flow. Reduced-motion mode and a WebGL fallback preserve the same controls.
7. The walkthrough targets 90 seconds. Measure verification time separately from candidate repair time. Assess verifier comprehension by asking what passed and whether identity was verified.

## 3. User and agent workflows

### Candidate

1. Open Studio and review the scope before granting consent.
2. Choose a synthetic persona and replay its work history. The agent routes the padded and scripted patterns to human review.
3. Follow the agent trace and inspect why CSV repair ranked first.
4. Restore the faulty input mapping in the challenge copy and decide how to handle invalid rows. Run the judge.
5. On failure, see only that a hidden case failed, then retry within the attempt budget. On pass, review the tested and observed claims. Include the inferred claim only if desired.
6. Issue and share the card with a link or QR. Revoke it from Studio when needed.

### Employer

1. Open a share link or scan the QR. No account is required for a demo card.
2. Read the tested skill and result, then inspect issuer, witness and current status.
3. Use the ledger to distinguish tested, observed, inferred and unproven statements. Change verifier language as needed.

### Agent

Consent → event replay and integrity check → evidence validation → optional human review → claim ranking → repair and hidden-case judge → issuance. If the reviewer records insufficient evidence, issue an assessment without a skill award. The product makes no hiring decision.

Each rule has a skill ID, required event types, importance and a Beta prior. The slice adds matched observations to the prior and uses normalized Beta variance as an uncertainty term. Priority is importance multiplied by uncertainty, with ties resolved by skill ID. Only registered challenge templates are eligible. Scores rank checks internally and never appear as skill percentages. A successful verdict changes the ledger to Challenge-tested. Priors require calibration before interpreting them probabilistically.

## 4. Architecture

```mermaid
flowchart LR
  C[Candidate Studio] -->|Consent and session actions| A[Local FastAPI]
  R[Standalone synthetic fixtures] --> A
  A --> E[SQLite evidence and session state]
  E --> D[YAML rule engine]
  D --> J[Constrained CSV runner and judge]
  J --> I[Credential issuer]
  E --> W[Demo witness signer]
  W --> I
  I --> P[Public card and status API]
  P --> V[Browser verifier]
  K[Origin-configured public keys] --> V
```

| Component | Technology and ownership |
| --- | --- |
| Studio and verifier | React 19, TypeScript, Vite, Motion, Radix primitives, Lucide, QR renderer |
| Evidence visualization | Three.js via React Three Fiber. Procedural geometry illustrates state, with a static fallback. The canvas owns no workflow state. |
| API and orchestration | Python, FastAPI, Pydantic request schemas. Stage guards on mutations and SQLite write transactions prevent duplicate issuance and stale state writes. |
| Event storage | SQLite sessions and append-only ordered events. Each event commits to the previous digest and its canonical server-generated payload. |
| Challenge | Versioned Python fixtures and CSV parser, typed input selection and invalid-row policy. No arbitrary code execution. New in-memory fixture per test. |
| Signing | Ed25519 via Python cryptography. The signing envelope carries exact base64url-encoded payload bytes so the UI never recanonicalizes a signature input. |
| Witness | Separate persisted local key and UTC timestamps. The demo verifier shows the single-host provenance. |
| Verification | Browser WebCrypto with keys from the trusted app origin, issuer and witness key roles, payload validation, freshness checks and a live revocation lookup. Verify against the expected deployment origin. |
| Deployment | Local FastAPI serves the built SPA and API from one origin. Vite proxies API during development. A local link works on the local laptop. Off-device sharing needs a reachable HTTPS deployment. |
| Optional AI | The Gemini API writes explanations from redacted, synthetic session metadata. A safety check replaces replies that overclaim, and built-in text takes over if Gemini is unreachable. Groq, other OpenAI-compatible services and local Ollama are alternatives. Verdicts stay deterministic. |

## 5. Data contracts and state

| Record | Fields |
| --- | --- |
| Session | Opaque local ID, consent timestamp, stage, agent decision, challenge, attempts, verdict, issued card ID |
| Event | Sequence, event type, allowlisted detail, UTC timestamp, previous digest, digest |
| Decision | Rule version, winning skill, candidate claims, priority inputs, chosen template |
| Verdict | Passed count (only on success), total, attempt number, acceptance state |
| Witness payload | Schema, evidence digest, UTC observation timestamp, key ID |
| Public card | Schema, card ID, per-card pseudonym, issued/expiry times, source, ledger entries, evidence head, signed witness receipt |
| Status | Card ID and active/revoked state, with online availability surfaced separately |

Session stages are Consent → Capture → optional Human review → Challenge or assessment-only preview → Issued. Revocation modifies card status while keeping the signed record immutable. Idempotent actions return the existing capture or issued result on retry. Each submission carries an attempt ID so a retried request returns its previous result.

| API | Contract |
| --- | --- |
| `POST /api/sessions` | Grant explicit consent and create a session |
| `GET /api/sessions/{id}` | Resume local state and inspect events, decision, challenge and verdict |
| `POST /api/sessions/{id}/capture` | Commit the synthetic evidence and choose a challenge |
| `POST /api/sessions/{id}/review` | Record a human disposition and choose a repair or assessment |
| `POST /api/sessions/{id}/repair` | Submit the typed repair and receive a pass or fail verdict |
| `POST /api/sessions/{id}/issue` | Store and return the signed card after a successful verdict |
| `POST /api/sessions/{id}/revoke` | Revoke the session's card |
| `POST /api/sessions/{id}/invite` | Assign one employer and selected fields, then mint a single-use access code |
| `POST /api/reveals/{id}` | Redeem a valid code once and return the selected synthetic fields |
| `GET /api/cards/{id}`, `GET /api/cards/{id}/status` | Public envelope and status |
| `GET /api/trust` | App-origin public issuer and witness keys |
| `GET /api/demo/metrics` | Run the labeled synthetic evidence fixtures and report agreement and false positives |

## 6. Privacy and claims policy

The MVP records only synthetic allowlisted event fields and keeps them in local SQLite. There is no background telemetry. Public payloads disclose a digest and curated claim IDs. Each card has its own random pseudonym. Omitted claims are excluded at issuance. The prototype uses signed JSON with pre-issuance selection. Pilot selective disclosure should use an established implementation of RFC 9901 with audience, nonce and holder verification.

| Label | Meaning shown to verifier |
| --- | --- |
| Proven | The expected issuer signed this record and the included demo witness receipt binds the same evidence digest |
| Challenge-tested | The task passed a defined suite of cases under the recorded constraints |
| Observed | Activity occurred in the selected synthetic evidence stream |
| Inferred | A rule suggested the skill from activity and no challenge confirmed it |
| Not proven | Candidate identity, original authorship, absence of outside help and source authenticity |

The witness timestamp reflects the demo signer’s clock. Anyone controlling the demo host controls its keys and evidence. Production needs separate trust infrastructure, authentication, explicit retention/deletion controls, appeal handling, and a review of event provenance. Anyone with the public URL can view the signed public payload. Expiry and revocation change its verification status.

### Pilot integration

- **Optional source adapter.** Confirm a sanctioned SDK or export schema with a sample before integration. Normalize workflow revision, step ID, operation, outcome, relative order and optionally declared AI assistance. Drop file contents, absolute paths, usernames and free-form logs before events leave the adapter. Record consent scope and source capability. Treat unsigned imports as candidate-supplied.
- **Review and appeals.** Queue inconsistent clocks, incomplete evidence and repeated-event anomalies with reason codes. A reviewer can resolve, request a new challenge or mark evidence insufficient. Keep decisions attributable and auditable. Permit candidates to appeal or withdraw a card.
- **Trust and disclosure.** Authenticate candidates and issuer operators. Deploy a witness with a separate key and service account. Publish trusted key IDs and validity windows, and maintain historical verification during rotation. Bind optional disclosures to a specific verifier and one-time challenge, with atomic nonce consumption.
- **Evaluation.** Compare candidates' repair verdicts with a human rubric before piloting. Log aggregate challenge completion, scoring disagreements, false flag rates and verification duration by scenario. Include language comprehension and keyboard-only task completion in the pilot review.

## 7. Round 2 standalone acceptance

The three selectable personas use hand-authored event fixtures. The genuine worker enters the competence loop, the padded profile waits for a decision to exclude idle time or record insufficient evidence, and scripted repetition requires a reviewer disposition before an assessment can be issued. The assessment carries a signed review outcome and never grants an untested skill.

The Studio can create an edited copy of an issued record to demonstrate failed signature verification. The verifier measures elapsed reviewer time separately from challenge time. The metrics page evaluates classifier outcomes against explicit fixture labels. See [the Round 2 walkthrough](ROUND2.md) for source disclosure, measured fixture results, and the first-time reviewer protocol.

Invitations are limited to one synthetic employer per card. A random code is delivered separately from the invitation URL, stored as a digest, and redeemed in a SQLite transaction with expiration and card status checks. Only selected identity fields are returned. The bearer invitation demonstrates the workflow before employer authentication is available.

## 8. Interface and demo

Use warm paper, violet, citrus, and Figtree typography. The landing page uses a Three.js evidence lattice and a clearly labeled example card to explain the product. Studio keeps its four-step rail, one active action, and an adjacent agent trace. The recruiter sees a compact card, the strongest claim, the source and judge receipts, and the claim limits. On small screens the primary action precedes supporting evidence. Use accessible semantic controls, visible focus, and reduced-motion support.

**Pitch order.** Replay the session, show why the agent picked CSV repair, demonstrate one failing repair, pass the challenge with the correct mapping, issue the card, then verify and revoke it. Lead with the repair and use revocation as a trust check. Keep a clean session available for restart.

**Build order.** Implement the vertical slice, then test repair failures, consent/expiry/status errors, privacy and browser behavior. Next, validate an approved work-source contract and expand the three Round 2 fixtures to seven labeled personas covering ordinary work, idle history, scripted repetition, copied work, explicit AI help, ambiguous evidence and manipulated logs. Measure rubric agreement, false flags and time to verify before expanding the pilot.

## References

- Team's Incursion 2027 idea submission, slides 2–8.
- [React Three Fiber installation and React compatibility](https://r3f.docs.pmnd.rs/getting-started/installation)
- [MDN WebCrypto signature verification](https://developer.mozilla.org/en-US/docs/Web/API/SubtleCrypto/verify)
- [RFC 9901 · Selective Disclosure for JWTs](https://www.rfc-editor.org/rfc/rfc9901.html)
