# IMPROVEMENT.md — Manifest freeze over ALL inputs

## What changed

This skill packages the reviewed two-stage loan workflow — Stage 2 plan comparison (`compare_plans.py`, rules 1-8 of the data dictionary) and Stage 3 payment check (`check_payments.py`, rules 9-10) — as a reusable Swarm Skill with the same three-role team (Leader + Payment Worker + Independent Reviewer), the three human approval gates (plan approval → manifest freeze → final acceptance) and the Reviewer's independent recompute. It adds **Improvement: manifest freeze over ALL inputs**.

### The frozen manifest

A single JSON file (`<out>/manifest.json`, built by `scripts/manifest.py build`) records the SHA-256 of **every** workflow input:

- `plans.csv`
- `affordability.csv`
- `loans.csv`
- `payment_batch.csv`
- `rules.json`

Both stage scripts take `--manifest <path> --expected-manifest-sha256 <approved hash>` and run a mandatory pre-flight: they recompute the SHA-256 of the manifest file itself and of each input they consume, and **refuse to run** (clear error, non-zero exit, no output written) when the manifest file's hash differs from the approved value or when ANY input hash drifts from the hash recorded in the manifest.

## Why it helps (benefit)

1. **One fingerprint instead of many.** In the original workflow the rules file was frozen by its own hash while the data CSVs were trusted implicitly. The manifest freezes ALL inputs under a single approved SHA-256, so a silent change to any CSV — not just the rules — is caught before any computation, not after.

2. **Auditable end to end.** The approval is bound to one machine-readable fingerprint (the manifest file's SHA-256). The Reviewer can independently verify that the on-disk inputs still match the frozen manifest, closing the gap where a changed input could otherwise be evaluated without notice.

3. **Structural, not voluntary.** The refusal is enforced inside both scripts' pre-flight — a drifted input makes the run fail with a non-zero exit before any plan metric or payment status is computed. No gate discipline can be skipped by accident.

4. **Reusable and portable.** Input/output paths are configurable via CLI with defaults resolved relative to the skill folder (no absolute paths), so the same frozen discipline applies to any future run on user-supplied synthetic data.

## Scope and limits

- The manifest freezes the *files*; it does not freeze the *interpretation* — the rules.json values (tolerance 0.01, REVIEW band 0.5-2.0, REJECT conditions, amount-due rules) are the frozen classification rules and are themselves part of the manifest.
- The manifest proves which bytes were approved, not when a person first saw them; the gate timestamps and the verbatim decisions remain the human record.
- The packaged scripts run the same formulas as the original project but ship with small synthetic `examples/` (not real data) and no previous answer values.
