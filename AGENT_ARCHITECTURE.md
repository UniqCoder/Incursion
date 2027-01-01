# Saakshi agent architecture

**Pitch:** Saakshi turns a consented workflow into a claim a candidate can re-demonstrate. It checks the work trace against a second observation channel, selects a bounded repair task, and releases a candidate-controlled skill record with a verifiable judge receipt.

## Product gap

| Reference product | What its public documentation describes | Saakshi's design opportunity |
| --- | --- | --- |
| [CodeSignal Skills Validation](https://codesignal.com/skills-validation/) | Role-aligned simulations, standardized skill scoring, and integrity safeguards | Start with the candidate's selected work trace and let that trace determine which skill to test |
| [HackerRank Hiring Integrity](https://www.hackerrank.com/solutions/integrity-test) | Assessment integrity signals, code similarity, explainable flags, and review | Use runner corroboration and an active repair to gather additional evidence while keeping source records local |
| [Credly Open Badges](https://support.credly.com/hc/en-us/articles/33251711887643-FAQs-for-Imported-Badges) | Issuer, criteria, and evidence metadata attached to a portable badge | Link the work evidence, chosen test, and executable verdict before issuance. Publish the card under a pseudonym. |

The differentiator is the combination in one loop: **provenance-aware triage → active skill verification → claim-bound evidence receipt**. This is a positioning claim about the reviewed public descriptions. It does not establish market exclusivity. The separation between verifying a credential and judging the truth of a claim follows the [W3C Verifiable Credentials Data Model](https://www.w3.org/TR/vc-data-model-2.0/), though this prototype uses its own signed JSON format.

## What the agent does

```mermaid
flowchart TD
  A[Candidate consents] --> B[Capture and verify hash-chained trace]
  B --> C[Compare run references with scoped runner observations]
  C -->|Direct contradiction in complete coverage| F[Hold claim and route to reviewer]
  C -->|Missing, partial or inconsistent evidence| R[Abstain and request review]
  C -->|Eligible trace| P[Rank executable claims]
  R -->|Reviewer permits an eligible test| P
  R -->|Insufficient evidence| I[Issue assessment with no skill award]
  F -->|Reviewer records disposition| I
  P --> T[Seed a repair in a sandbox copy]
  P -->|No supported test| R
  T -->|Judge verifies all six cases| S[Sign evidence-bound judge receipt]
  T -->|Failed case| K[Allow bounded retry]
  K --> T
  S --> V[Issue pseudonymous skill card]
  I --> W[Employer verifier]
  V --> W
```

1. **Observe.** The local capture adapter assigns event sequence, elapsed time and run references. The evidence chain commits to the trace. The broker dispatches a closed set of CSV jobs to a separate Python process. The process reads and writes actual temporary files, reopens each result, and signs a receipt for the observed outcomes. The witness signs both the trace head and manifest digest.
2. **Decide.** The versioned policy emits a disposition, an action and reason codes. A completion claiming a missing run is a contradiction only when the runner's scoped coverage is complete. Partial coverage, duplicated references, missing records, unresolved gaps, copied-in artifacts without a contribution trail, and conflicting outcomes request review. A short documented pause or explicitly excluded break does not count as an unexplained gap. Timing is a review signal, never a fraud verdict.
3. **Plan.** The claim catalog looks for ordered evidence. For CSV repair that means an error, a mapping change and a subsequent completion. The agent ranks executable claims by importance and an internal uncertainty heuristic. These scores prioritize a test and are not calibrated probabilities. The current catalog has one executable challenge family. If nothing matches, the workflow asks for review.
4. **Act.** The agent creates a bounded CSV mapping repair. The runner takes typed changes only. A random variant picks one of 54 business briefs and seeds six server-only checks covering CSV quoting, headers, whitespace, malformed rows and amount limits. Exactly one configuration satisfies each brief. The candidate has three attempts and learns only whether all cases passed, because a case count or a named fault would let a guesser skip the brief. The test demonstrates the repair under this sandbox's conditions.
5. **Verify.** The local judge signs a receipt for the test suite, variant, skill, outcome and trace digest. The issuer checks the judge and runner bindings before issuance. The browser checks the issuer, witness, runner and applicable judge signatures, cross-checks the bindings and checks expiry and revocation. The card publishes no private trace, raw run outcomes, hidden inputs, identity fields, or claim confidence scores by default.
6. **Defer.** A strong contradiction holds the claim and requires a reviewer disposition. Ambiguous evidence can proceed only if a supported repair can still test the skill. An insufficient-evidence assessment can be signed without a competence claim.

## Authority and limitations

| Authority | Can establish | Outside its authority |
| --- | --- | --- |
| Local runner | The brokered CSV process succeeded or failed in its receipt's scope | Authorship, user actions, off-runner work, or a host administrator's integrity |
| Local evidence witness | The recorded trace and scoped runner manifest match the signed receipt | Real-world source authenticity, truth of the event, or independent timestamping |
| Evidence policy | Consistency with the observed channel and whether to test, pause, or hold | Identity, intent, authorship, AI use, or a hiring decision |
| Sandbox judge | A specific repair passed all six cases for one variant | General competence, original authorship, or whether anyone assisted |
| Issuer and browser verifier | Expected keys, signed record integrity, matching receipts, expiry and online status | Truth beyond the documented scope and trusted deployment |
| Demo reviewer | Record a disposition and permit a supported test | Production reviewer authentication or case management |

The standalone broker and runner are different processes on the same host and use distinct signing keys. This separates where outcomes are observed from where claims are made. It is not an administrative or hardware trust boundary. The runner accepts fixed job profiles via local IPC, writes to its own temporary directories, and has no remote execution endpoint. An empty sealed window establishes that this broker dispatched zero jobs. It cannot establish that no work happened elsewhere. A timeout or invalid runner response leaves capture retryable without saving a false contradiction. Production milestones include independently authenticated sources, attested coverage, and authenticated review.

## Implementation map

- [server/agent.py](server/agent.py) owns evidence policy, coverage decisions and reason codes.
- [server/engine.py](server/engine.py) owns capture, trace checks, claim planning, and the typed repair runner.
- [server/runner.py](server/runner.py) owns the local child process, closed execution window, nonce binding and receipt verification. [server/workflow.py](server/workflow.py) defines the fixed CSV operation.
- [server/main.py](server/main.py) owns the state machine, receipt binding, SQLite transactions and card issuance.
- [src/verify.ts](src/verify.ts) checks the signed payloads and their bindings in the browser.
- [EVALUATION.md](EVALUATION.md) separates the demo smoke test, v1 regression and fresh v2 evaluation.
