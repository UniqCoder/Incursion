# Saakshi evidence-policy evaluation

Run `python -m server.evaluation` or open **Metrics**. The evaluator starts the standalone local runner and reruns the available jobs. Reference labels and rationale stay outside the agent. The three interactive demo personas remain separate and still produce their expected dispositions.

## Local runner · fresh v3 set

The [16 fresh scenarios](data/local-runner-v3.json) contain job requests and expected decisions, rather than prewritten success manifests. The runner actually processed the available local CSV jobs, including valid output, header-only output, missing inputs and invalid headers. Two fixtures deliberately model unavailable coverage. This is a small synthetic evaluation of evidence triage.

| Measure | Result |
| --- | ---: |
| Exact decision agreement | 14/16 (87.5%) |
| Trace-only comparison on these same cases | 5/16 (31.25%) |
| Legitimate cases unnecessarily referred or flagged | 0/5 |
| Expected flags spotted | 4/5 |
| Expected flags referred instead | 1/5 |
| Expected-review cases cleared for a skill test | 1/6 |

The trace-only comparison uses the current trace rules with no runtime observations. It abstains on uncorroborated run claims, so its low exact agreement includes legitimate activity sent to review and contradictions it cannot confirm.

- **L15:** A genuine runner success accompanied fabricated human actions. The agent cleared the trace for testing even though the reference called for review. Execution evidence cannot establish who performed the reported steps.
- **L16:** The scripted trace had no available runner observation. The agent requested review rather than asserting a contradiction. An actual child-process outage in Studio leaves capture retryable.

Here `clear` is triage eligibility. It does not award a skill. All jobs were controlled local CSV scenarios. This does not establish accuracy on other workflows or on real users.

## Earlier benchmark cohorts

| Dataset | Original exact accuracy | Version 2 exact accuracy | Version 2 clean referrals or flags | Scripted sessions cleared, original → v2 |
| --- | ---: | ---: | ---: | ---: |
| [v2 held-out](data/held-out-v2.json) · 18 new scenarios | 6/18 (33.3%) | 16/18 (88.9%) | 0/6 | 5/6 → 1/6 |
| [v1 regression](data/held-out-v1.json) · 24 earlier scenarios | 9/24 (37.5%) | 13/24 (54.2%) | 3/8 | 5/8 → 1/8 |

The v2 scenarios were authored before this implementation was run. Both datasets are small, synthetic and intentionally balanced. The new set includes separate simulated runner observations on selected cases. The older set contains event traces only. The original detector used trace shape and idle markers, so the comparison measures the updated architecture as a whole, including its use of additional evidence. It does not estimate performance on real candidates.

## Fresh evaluation confusion matrix

| Reference decision | Cleared for testing | Sent to review | Flagged for review |
| --- | ---: | ---: | ---: |
| Clear | 6 | 0 | 0 |
| Review | 0 | 6 | 0 |
| Flagged | 1 | 1 | 4 |

A false positive counts any unexpected review referral or flag on clean evidence. A scripted session sent to review is an exact-class miss and is still intercepted. `Clear` means the evidence can be considered for a scoped test. It is not a competence award.

- **N17:** Six scripted completions lacked adequate work evidence and run corroboration. The agent requested human review because it could not establish a direct conflict.
- **N18:** A fabricated but plausible trace cleared triage. No independent execution record was available to contradict it. Qualification for a challenge did not award a skill.
- **v1 regression:** The agent referred seven of eight scripted scenarios to review and cleared one. It avoided the previous hard flag on legitimate repetition but still referred three legitimate sessions. It routed all eight review cases to review. The old planned-break example lacked a structured exclusion, and two legitimate batch/check traces lacked an observed action or correlating receipt.

The next validation should separately measure false accusations, review burden, rates of unsupported records receiving a skill, and tests whose judgments change under incomplete source coverage. Measure on a fresh labeled set after changing policy thresholds or adding data sources.
