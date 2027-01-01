# Incursion 2027 Round 2 · RP-4

## Project details

**Saakshi** turns consented work sessions into privacy-first skill records. Its agent separates integrity, provenance and demonstrated competence. A synthetic CSV workflow makes the difference visible. The browser checks the signature and status, while the hidden-case judge supplies evidence for a specific skill. A flagged signed assessment can verify cryptographically and still carry no skill award.

**Stack:** React 19, TypeScript, Three.js and React Three Fiber, Motion, Radix UI, Vite, Python, FastAPI, Pydantic, YAML rules, SQLite, SHA-256, Ed25519 via Python cryptography, and browser WebCrypto.

## Data source and generation

The inputs, work traces and identities are synthetic. No external application, event feed, organizer dataset, or personal data is required. The fixtures are in [server/engine.py](server/engine.py). Once a candidate consents, the agent records the trace and a separate local process runs the brokered CSV jobs, returning signed observations of actual success or failure.

| Fixture | How generated | Intended decision |
| --- | --- | --- |
| Genuine worker | Four distinct actions covering a workflow start, mapping failure, repair and successful output | Clear and eligible for the repair |
| Padded profile | The same work plus one explicit synthetic long-idle event | Uncertain and routed to a human reviewer |
| Scripted fake | Eight claimed scoped completions and no CSV jobs dispatched to that local execution window | Runner contradiction flagged and routed to a human reviewer |

Each session draws a business brief from 54 combinations, and the repair runner seeds six backend-only synthetic CSV cases that only the matching settings pass. They cover ordinary rows, quoted data, whitespace normalization, malformed amounts, and blank or negative entries. Fixture intent is known by construction. A runner contradiction describes an evidence mismatch under the simulated coverage, not a finding about the candidate's intent. Copied-work attribution and broader detection need validated provenance and a larger labeled corpus. Example candidate, college, and employer labels are invented.

## Trust and disclosure

- The issuer signs the exact card bytes. The separate demo witness key signs the evidence digest and timestamp. Both keys are on the local host, and the verifier trusts that deployment’s configured public keys.
- The public card gives a randomized pseudonym, assessment/review outcome, any disclosed skill claims, the evidence digest, witness receipt, issuance and expiry. The online status endpoint supplies revocation.
- The candidate can disclose name, college, or both to one selected synthetic employer. The recipient opens a private invitation with a separately shared random code. Redemption is atomic, expires after 15 minutes, and is restricted to an active card. The app demonstrates a scoped bearer invitation. Production requires authenticated employer accounts or holder/audience binding to establish who redeemed it.
- An issuer signature establishes integrity and signer. The evidence chain and local witness do not establish identity, source authenticity, authorship, or whether the candidate used outside help. For flagged evidence, a signed assessment carries the review disposition without a skill award.

## Metrics

Open **Metrics** for the three labeled demo fixtures and the separate [v2 held-out and v1 regression evaluations](EVALUATION.md).

| Metric | Result or collection method |
| --- | --- |
| Validation accuracy | 3/3 correctly labeled fixtures, from the current deterministic fixture run |
| False positives | 0/1 clean fixture incorrectly flagged or referred. The padded persona is expected to receive human review. |
| Verification time | Ask an independent first-time reviewer to open the genuine public card, identify the tested result and one limitation, then click **Finish timed check**. Record the displayed elapsed seconds and whether it meets the under-60-second target. A human trial is still pending. |
| Fields disclosed | Public card has zero name/college fields. The private invitation returns exactly the checked fields. Demonstrate both fields once, then reopen to show the invite is spent. |

The three demo fixtures are a smoke test. The local runner matched 14/16 reference decisions on a separate set using actual process execution against synthetic inputs. It referred one expected flag to review and cleared one case that warranted review. See the [fresh set, historical results, and evaluation limits](EVALUATION.md).

## Recording plan (approximately 4 minutes)

| Time | Show |
| --- | --- |
| 0:00–0:25 | Explain why verifying the signature and testing competence are separate. Point to the synthetic data label. |
| 0:25–1:35 | Genuine persona, consent, agent trace, one wrong repair, then read the brief aloud and pass all six cases and a signed card. Open the genuine card and verify an edited copy beside it. |
| 1:35–2:20 | Padded persona and the reviewer decision to exclude idle activity. Show the tested card with its review note. |
| 2:20–2:55 | Scripted persona, runner contradiction, human disposition, and signed assessment with no skill award. |
| 2:55–3:35 | On the genuine card, show hidden identity, choose disclosure fields, open the employer invitation, and redeem once. |
| 3:35–4:15 | Show live fixture metrics and an independent first-time reviewer's timed result. Explain the local witness and source limitations. |

For submission, publish the source repository and recording links and check them as a signed-out viewer. A reachable HTTPS deployment is needed if including a live link outside the recording laptop.
