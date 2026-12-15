# Execution Guardrails

## Resource Constraints

| Item | Limit | Reason |
|---|---|---|
| `max_parallel_teammates` | 1 | The workflow is a strict serial pipeline (manifest → Stage 2 → Stage 3 → review); no parallel fan-out exists, so at most one teammate runs at a time. |
| `total_wall_clock_budget` | 2 h | Upper bound for one full run including all sequential stages and the human approval waits; the human gates dominate wall-clock (approvals are human-paced, so this is a budget for agent work, not a promise of a quick run). |
| `total_token_budget` | 150k tokens | Across all roles; the review step (own from-scratch implementation + full row-by-row recompute) is the largest consumer; keeps one teammate from exhausting context. |
| `per_role_token_budget` | 40k per worker; 60k for Reviewer | Asymmetric: the Reviewer re-derives everything independently, so it gets a larger slice than the Worker; the Leader is lightweight (orchestration + notes append). |
| `freeze_wait_policy` | unbounded human wait | The plan approval, manifest freeze and final acceptance are human decisions; the run waits without timeout for explicit approval and never infers one. |

## Behavioral Constraints

Team-level rules — distinct from per-role Boundary which constrains a single role.

- **Leader-as-orchestrator only**: the Leader dispatches teammates, enforces the three gates, binds approvals to the manifest fingerprint, and integrates outputs. The Leader does NOT author any deliverable content (manifest, plan comparison, payment report, Agent check summary) and does NOT run the checker scripts.
- **Worker-does-not-decide**: the Payment Worker authors the manifest and runs the two checkers, but never approves a plan, freezes a manifest or accepts results — those are the human's calls through the Leader.
- **Reviewer-does-not-author**: the Independent Reviewer authors ONLY its review code/results and the Agent check summary. It must NOT author the manifest, the plan comparison, or the payment report.
- **Method independence (A-pattern isolation is the value)**: the Reviewer MUST recompute with a different method (decimal arithmetic + closed-form balance/payment) and MUST NOT read the Worker's `compare_plans.py` / `check_payments.py` — a shared bug must surface as a disagreement.
- **Stage isolation (C-pattern)**: each stage MUST NOT modify upstream stage outputs — manifest, plan comparison and payment report are write-once artifacts; corrections go to a clearly named revision directory, never in place (see Failure Handling).
- **Freeze-then-run discipline**: no computation of plan metrics or payment statuses before the manifest freeze gate passes. Both scripts enforce the approved manifest hash themselves and refuse on any drift.
- **Approval discipline**: approval is only an explicit human message in chat, recorded verbatim and bound to the fingerprint. Silence, a plan, or a task state never counts as approval. Undecided gates stay pending.
- **No-inference rule for decisions**: the three human decisions (plan approval, manifest freeze, final acceptance) are recorded from the human's exact words; the Leader never paraphrases or fills in missing gates.
- **Preservation and no-publish**: preserve all prior work; never overwrite an existing output; no installs, no credential changes, no commits/pushes/publishing without explicit human go-ahead. Never open any folder named "reference" (except the single allowed file `checks/check_outputs.py` copied verbatim by the packager).
- **Contradiction handling**: when the Reviewer disagrees with an artifact, the Leader surfaces the disagreement verbatim in the Final Report. The Leader NEVER mediates, picks a winner, or averages findings — resolution is the human's call.

## Failure Handling

### (a) Teammate failure

| Failure mode | Response |
|---|---|
| Teammate timeout | Retry once (single retry only). On 2nd timeout, mark the role's section in the Final Report as `[ROLE MISSING — teammate timed out]` and proceed with the remaining roles' outputs. |
| Malformed teammate output (does not match Output Schema) | Re-dispatch with the schema explicitly inlined and a "your previous output was malformed" preamble. Max 1 retry. On 2nd malformed output, mark as `[ROLE MISSING — malformed output]` and proceed. |
| Teammate refuses to run a mandated step (e.g. Worker claims it cannot build the manifest) | Re-dispatch with the role's `Boundary > Mandatory` rule restated. If it still refuses, mark as `[ROLE INCONCLUSIVE]` and surface verbatim in the report. |
| Output file missing (tool refuses to overwrite; output not produced) | Check task states and tool activity before resuming — the Worker may still be running; do NOT restart the whole pipeline or overwrite existing work. If a real error requires a correction, the Leader explains which files depend on it, records the reason, and uses a clearly named revision directory (e.g. `<out>/revisions/<reason>/`). |
| Manifest-freeze mismatch (manifest file SHA-256 != approved hash, or an input hash drifts) | Both scripts refuse to run. The Leader surfaces the mismatch: either an input changed (re-freeze required — never a silent override) or the approved hash is stale (fix the approval record before proceeding). |

### (b) Input over-scale / environment degradation

| Trigger condition | Degraded mode |
|---|---|
| Input file missing or invalid at pre-flight (plans, affordability, loans, payment batch, rules) | Stop at Step 0; report the missing `required: true` item to the human; human decides whether to proceed or abort. |
| `python3` or any of `scripts/manifest.py` / `scripts/compare_plans.py` / `scripts/check_payments.py` unavailable | Stop at Step 0 — the fixed rules require the stdlib-only CLI; there is no acceptable fallback implementation (the Reviewer's independent code is a check, not a substitute). |
| Batch larger than expected (e.g. > 1000 rows) | Keep the same one-row-per-batch-row discipline; the report is written in a single pass. If the batch is extremely large, warn the human that the token budget for the review step may be exceeded and consider splitting the review. |
| Input CSV columns do not match the declared schema | Stop at Step 0 — the scripts require the documented columns; flag the mismatch to the human. |
| Reviewer preparation started early (before freeze) | Allowed: the Reviewer may prepare tooling and read the rules, but MUST NOT compute any plan/payment result until the freeze passes; the summary itself is authored only after both stage outputs exist. |

### Escalation rules

- If 50%+ of roles return `[ROLE MISSING]`, the run is **FAILED** — emit a partial report with an explicit "FAILED: insufficient role coverage" header and surface to the human.
- If `total_wall_clock_budget` is exceeded, halt all in-flight teammates, emit whatever partial outputs exist, and tag the report `INCOMPLETE: budget exceeded`.
- If `total_token_budget` is exceeded mid-run, halt new dispatches, allow in-flight to complete, emit a partial report tagged `INCOMPLETE: token budget exceeded`.
- Approval gates are human-paced and never timed out: a pending freeze or acceptance is recorded as `status: pending`, not as a failure.
