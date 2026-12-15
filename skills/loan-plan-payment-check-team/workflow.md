# Workflow: Manifest-frozen loan plan comparison and payment check with three human gates and independent review

## Overview

```mermaid
graph TD
  A[Leader: Pre-flight + plan approval gate 1] --> B[Payment Worker: build manifest<br/>freeze ALL inputs SHA-256]
  B --> C{Gate 2: manifest freeze<br/>human approves manifest + SHA-256}
  C -- approved --> D[Payment Worker: compare_plans.py<br/>Stage 2 plan comparison]
  D --> E[Payment Worker: check_payments.py<br/>Stage 3 payment report]
  E --> F[Independent Reviewer: recompute +<br/>row-by-row comparison]
  F --> G{Gate 3: final acceptance<br/>human accepts or requests revision}
  G -- accept --> H[Leader: final report + notes<br/>verbatim decisions]
  G -- revise --> F
  C -- reject/drift --> B
```

Pattern: **C** — a specialization pipeline with hard handoffs (Stage 2 plan comparison → Stage 3 payment check → independent review) and quality gates between stages, with a separate Independent Reviewer (adversarial blind-spot guard, A-flavoured) at the final gate. Single-agent failure mode being solved: stage-boundary blurring and convergent self-review — the person who computes the payment report cannot be the same one who verifies it, and neither can decide anything the human has not approved.

**Improvement (manifest freeze over ALL inputs):** ONE manifest records the SHA-256 of plans.csv, affordability.csv, loans.csv, payment_batch.csv and rules.json. Both `compare_plans.py` and `check_payments.py` refuse to run if the manifest file's own SHA-256 differs from the approved value or if ANY input hash drifts from the manifest. The freeze happens at gate 2, before any computation.

## Detailed Steps

### Step 0 — Pre-flight: dependency and data check

- **Executor**: Leader
- **Input**: [dependencies.yaml](dependencies.yaml), skill folder paths
- **Action**: verify `python3` (stdlib-only, offline), `scripts/manifest.py` (build/verify), `scripts/compare_plans.py`, `scripts/check_payments.py`, `checks/check_outputs.py`, and that the configured input paths (plans, affordability, loans, payment batch, rules) exist. Confirm no prior outputs exist at the target paths or that preservation is in place. Declare the input CSV columns (see dependencies.yaml `data` section).
- **Output**: pre-flight report to the human; missing `required: true` items block start.
- **Quality gate**: human decides go/no-go (Agent does NOT auto-decide).

### Step 1 — Plan approval gate (gate 1)

- **Executor**: Leader ↔ human
- **Input**: team plan (gate order, owners, dependencies, boundaries, the manifest-freeze improvement)
- **Action**: Leader presents the plan; human explicitly approves in chat (verbatim words recorded).
- **Output**: plan-approval decision recorded (for the final note); gate 1 passes.
- **Quality gate**: no manifest build starts until the human explicitly approves. If the human does not approve, the run stops (pending gate — never inferred).

### Step 2 — Build the frozen manifest (serial)

- **Executor**: Payment Worker
- **Input**: the five configured inputs (plans, affordability, loans, payment batch, rules)
- **Action**: run `python3 scripts/manifest.py build --plans ... --affordability ... --loans ... --batch ... --rules ... --out <out>/manifest.json`. The manifest records the SHA-256 of ALL five inputs (manifest freeze over ALL inputs).
- **Output**: `<out>/manifest.json` with its SHA-256 printed.
- **Serial / Parallel**: serial.
- **Quality gate**: manifest exists, contains all five `files` entries, and its SHA-256 is printed; fail → re-run build after fixing input, never by hand-editing JSON.

### Step 3 — Manifest freeze gate (gate 2)

- **Executor**: Leader ↔ human
- **Input**: `<out>/manifest.json`, its SHA-256, and a content summary (five input hashes)
- **Action**: Leader presents the manifest path, its SHA-256 and the five recorded input hashes; the human explicitly approves the freeze in chat. The approved hash becomes the single `APPROVED_MANIFEST_SHA256` used by both scripts.
- **Output**: freeze decision recorded verbatim; `APPROVED_MANIFEST_SHA256` bound to the on-disk manifest version.
- **Quality gate**: the freeze stays pending until the human explicitly approves — never inferred from silence or plan approval. If the human rejects, the Worker may re-build the manifest (new hashes) and re-present.

### Step 4 — Stage 2: plan comparison (serial, post-freeze)

- **Executor**: Payment Worker
- **Input**: plans.csv, affordability.csv, `APPROVED_MANIFEST_SHA256`
- **Action**: run `python3 scripts/compare_plans.py --plans ... --affordability ... --manifest <out>/manifest.json --expected-manifest-sha256 <APPROVED_MANIFEST_SHA256> --out-dir <out>/`. The script's manifest-freeze pre-flight refuses to run if the manifest file hash or any input hash drifts.
- **Output**: `<out>/plan_comparison.csv`, `<out>/schedules.csv`, `<out>/plan-comparison.md`.
- **Serial / Parallel**: serial.
- **Quality gate**: all three outputs exist and the script exited 0; fail → surface the drift/error to the Leader (a drift means the freeze is stale — re-freeze, never bypass).

### Step 5 — Stage 3: payment check (serial, post-freeze)

- **Executor**: Payment Worker
- **Input**: loans.csv, payment_batch.csv, rules.json, `APPROVED_MANIFEST_SHA256`
- **Action**: run `python3 scripts/check_payments.py --loans ... --batch ... --rules ... --manifest <out>/manifest.json --expected-manifest-sha256 <APPROVED_MANIFEST_SHA256> --out <out>/payment_report.csv`. Also demonstrate the wrong-hash refusal once (deliberately wrong `--expected-manifest-sha256`, capture the refusal).
- **Output**: `<out>/payment_report.csv` — one row per batch row in file order (none dropped), columns row_no, payment_id, loan_id, installment_no, amount_paid, amount_due, difference, ratio, status, reason; REJECT rows leave amount_due/difference/ratio blank; every row carries a status and a reason.
- **Serial / Parallel**: serial.
- **Quality gate**: report row count == batch row count; known answers verified against the frozen inputs (the packaged examples document their own expected counts and known answers in [examples/CHECKS.md](examples/CHECKS.md)); wrong-hash refusal captured with exit != 0; fail → kick back to Step 5 with the specific issue.

### Step 6 — Independent review (serial)

- **Executor**: Independent Reviewer
- **Input**: raw CSVs (plans, affordability, loans, payment batch), rules.json, `<out>/plan_comparison.csv`, `<out>/payment_report.csv`
- **Action**: write a from-scratch stdlib recompute (decimal arithmetic + closed-form balance/payment — a DIFFERENT method from the Worker's; never read `compare_plans.py`/`check_payments.py`), recompute every plan metric and every batch row's amount_due/status, compare row by row against the Worker's outputs, and write the review code + detailed results + the Agent check summary into `<out>/review/` and the notes.
- **Output**: review code/results under `<out>/review/`; agreement report (all statuses agree, or each disagreement verbatim).
- **Serial / Parallel**: serial; runs only after the freeze and both stage outputs exist.
- **Quality gate**: all batch rows recomputed and compared (none skipped); REJECT rows checked for blank amount_due/difference/ratio; agreement reported or disagreements listed verbatim; fail → surface disagreements to the Leader/human (never silently resolved).

### Step 7 — Final acceptance gate (gate 3)

- **Executor**: Leader ↔ human
- **Input**: status counts (MATCH / REVIEW / FLAG / REJECT), Reviewer's agreement report, limitations
- **Action**: Leader presents the counts, the Reviewer's agreement (or disagreements), and the limitations; the human accepts or requests a targeted revision.
- **Output**: final-acceptance decision recorded verbatim.
- **Quality gate**: acceptance is explicit in chat — never inferred. If the human requests changes, kick back to the relevant step (Step 4/5/6) as a NEW cycle with a clearly named revision directory.

### Step 8 — Final: emit notes + completion report

- **Executor**: Leader
- **Input**: Worker outputs, Reviewer summary, the three verbatim human decisions
- **Action**: Leader writes the notes (`<out>/payment-check-notes.md`) — Agent check summary (method, rows checked, counts, approved manifest hash, freeze-then-run order, unresolved issues) — then appends the human's three decisions verbatim, preserving the Reviewer's section.
- **Output**: notes file + completion report in the format below.

#### Final Report Format

```markdown
# Payment Check Completion Report

## Summary
<1-3 sentence overview: what was frozen, what was checked, counts>

## Status counts
- MATCH: {n} | REVIEW: {n} | FLAG: {n} | REJECT: {n} (rows checked: {n} / {batch rows})

## Approved fingerprint
- Approved manifest SHA-256: {APPROVED_MANIFEST_SHA256}

## Known answers
- {known answer} -> {status}: {evidence}

## Reviewer agreement
- {all statuses agree | verbatim disagreements}

## Human decisions (verbatim)
- Plan approval: {EXACT_WORDS}
- Manifest freeze: {EXACT_WORDS}
- Final acceptance: {EXACT_WORDS}

## Limitations
- {bullets}
```

## Acceptance Criteria

- All roles returned outputs matching their `## Output Schema` (no malformed responses).
- Gate order held: plan approval → manifest freeze → Stage 2 → Stage 3 → review → final acceptance; no stage started before its gate passed.
- Manifest freeze enforced: both scripts refused to run on a wrong `--expected-manifest-sha256` / drifted input, and the refusal was demonstrated and reported.
- `payment_report.csv` has one row per batch row (none dropped), correct columns, REJECT rows blank in amount_due/difference/ratio, every row with a status and a reason.
- Known answers verified against the frozen inputs.
- Reviewer reported agreement on all statuses, or listed each disagreement verbatim.
- The three human decisions recorded verbatim in the notes, preserving the Reviewer section.
