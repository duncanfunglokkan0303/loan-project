# Examples — Expected CHECKS (synthetic, not real data)

These are SMALL SYNTHETIC inputs for smoke-testing the packaged skill. They are
NOT the real loan-project data and they are NOT expected-answer files. Run the
two stage scripts against `examples/` and check that the results match the
expectations below.

## Frozen manifest

The example inputs are frozen by `examples/manifest.json` (manifest freeze over
ALL inputs: plans + affordability + loans + payment batch + rules).

- Manifest file SHA-256: `33c6cec1767725ecde4adc6a5b9529ee1d2d2e6768d73fb19649c81cc76e9d15`
  (this is the value to pass as `--expected-manifest-sha256` for the examples;
  a different run on user data requires its own freshly frozen manifest)

## Stage 2 — compare_plans.py (plans.csv: 2 plans)

| Plan | monthly_payment | monthly_outflow | total_interest | total_fees | total_cost | effective_apr_pct | affordability | rank_total_cost |
|---|---|---|---|---|---|---|---|---|
| A (Short Term) | 173.98 | 173.98 | 87.72 | 0.00 | 87.72 | 8.000 | PASS | 1 |
| B (Long Term) | 90.45 | 92.45 | 170.91 | 48.00 | 218.91 | 10.178 | PASS | 2 |

- Monthly outflow = PMT + monthly_fee (B adds the 2.00 fee).
- Identity: total_cost = total_paid + upfront fee − principal holds (0.00).
- Self-check (--self-check) prints 5 checks, all PASS, exit code 0.
- WRONG-HASH REFUSAL: run with a deliberately wrong `--expected-manifest-sha256`
  → clear "MANIFEST FREEZE check FAILED" error, exit code 1, no outputs written.

## Stage 3 — check_payments.py (payment_batch.csv: 10 rows)

Expected counts: **MATCH = 3, REVIEW = 1, FLAG = 1, REJECT = 5** (10 rows, none dropped).

Known answers:
- L001 instalment 1 (payment 1066.19): amount due **1066.1855**, status **MATCH** (|diff| 0.0045 ≤ 0.01).
- L002 instalment 1 (payment 500.00): amount due **500.0000**, status **MATCH**.
- L002 instalment 5 (payment 600.00): amount due 500.0000, ratio **1.20** → **REVIEW**.
- L002 instalment 2 (payment 2000.00): amount due 500.0000, ratio **4.00** → **FLAG**.
- REJECT rows (amount_due/difference/ratio blank, reason present):
  - P006 (L999): unknown loan_id
  - P007 (L002, instalment 13): instalment outside 1..12
  - P008 (L002, instalment 3): amount_paid blank
  - P009 (L002, instalment 4): amount_paid −100.00 zero or negative
  - P005 (2nd occurrence, instalment 6): duplicate payment_id

- WRONG-HASH REFUSAL: run with a deliberately wrong `--expected-manifest-sha256`
  → clear "MANIFEST FREEZE check FAILED" error, exit code 1, no report written.

## Command reference (run from the skill root)

```
MANIFEST_SHA=33c6cec1767725ecde4adc6a5b9529ee1d2d2e6768d73fb19649c81cc76e9d15

python3 scripts/manifest.py verify --manifest examples/manifest.json \
    --expected-manifest-sha256 "$MANIFEST_SHA" \
    --plans examples/plans.csv --affordability examples/affordability.csv \
    --loans examples/loans.csv --batch examples/payment_batch.csv \
    --rules examples/rules.json

python3 scripts/compare_plans.py --plans examples/plans.csv \
    --affordability examples/affordability.csv \
    --manifest examples/manifest.json --expected-manifest-sha256 "$MANIFEST_SHA" \
    --out-dir output/ --self-check

python3 scripts/check_payments.py --loans examples/loans.csv \
    --batch examples/payment_batch.csv --rules examples/rules.json \
    --manifest examples/manifest.json --expected-manifest-sha256 "$MANIFEST_SHA" \
    --out output/payment_report.csv
```
