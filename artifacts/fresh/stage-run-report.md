# Stage Run Report — fresh run on data/loan_case2 (t3-fresh-stages)

APPROVED_MANIFEST_SHA256 = 1d4c01298f7ad403a7b2d14bd882d8faea556ec6be347e7acc0c93d0273d3396
Freeze gate (gate 2): approved by human via Leader. Date: 2026-12-15.

## Stage 2 — compare_plans.py (exit 0)

Command (run from project root /Users/lokkanfung/Documents/loan-project):
```
python3 skills/loan-plan-payment-check-team/scripts/compare_plans.py \
  --plans data/loan_case2/plans.csv \
  --affordability data/loan_case2/affordability.csv \
  --manifest artifacts/fresh/manifest.json \
  --expected-manifest-sha256 1d4c01298f7ad403a7b2d14bd882d8faea556ec6be347e7acc0c93d0273d3396 \
  --out-dir artifacts/fresh/
```
Tool output:
```
Manifest freeze check passed: plans.csv and affordability.csv match the approved manifest (1d4c01...d3396).
Input check passed: unique plan IDs, principal > 0, rates >= 0, terms positive integers, fees >= 0, exactly one affordability row, all numbers parse.
Wrote: artifacts/fresh/plan_comparison.csv
       artifacts/fresh/schedules.csv
       artifacts/fresh/plan-comparison.md
EXIT CODE: 0
```

Saved files:
- artifacts/fresh/plan_comparison.csv
- artifacts/fresh/schedules.csv
- artifacts/fresh/plan-comparison.md

Results (plan_comparison.csv):
| plan | outflow $/mo | total cost $ | eff APR % | aff | rank |
|---|---|---|---|---|---|
| F Zero Promo | 1000.00 | 360.00 | 5.661 | FAIL (cap 900.00) | — |
| G City Bank | 534.35 | 1004.34 | 7.956 | PASS | 1 |
| H Long Term | 226.45 | 1647.29 | 5.207 | PASS | 2 |

Script self-checks: ALL PASSED — zero-rate fallback PMT=P/n=166.666667; per-plan invariants (sum principal_paid=12000.00, final balance 0, identity total_cost-(total_paid+upfront-principal)=0); sensitivity (+1pp rate -> cost up for all); negative-rate copy rejected; plan F formula PMT=1000.00 vs CSV 1000.00.

## Stage 3 — check_payments.py (exit 0)

Command (project root):
```
python3 skills/loan-plan-payment-check-team/scripts/check_payments.py \
  --loans data/loan_case2/loans.csv \
  --batch data/loan_case2/payment_batch.csv \
  --rules artifacts/fresh/rules.json \
  --manifest artifacts/fresh/manifest.json \
  --expected-manifest-sha256 1d4c01298f7ad403a7b2d14bd882d8faea556ec6be347e7acc0c93d0273d3396 \
  --out artifacts/fresh/payment_report.csv
```
Tool output:
```
Manifest freeze check passed: loans.csv, payment_batch.csv and rules.json match the approved manifest (1d4c01...d3396).
Wrote 8 rows to artifacts/fresh/payment_report.csv
Counts: FLAG=1, MATCH=4, REJECT=2, REVIEW=1
EXIT CODE: 0
```

Saved file: artifacts/fresh/payment_report.csv

Row/status counts: total 8 rows == batch data rows 8 (file order 1..8, none dropped).
- MATCH 4: Q001, Q003, Q004, Q008
- FLAG 1: Q002 (paid 100000.00 vs due 1000.0000, ratio 100.00)
- REVIEW 1: Q005 (paid 480.00 vs due 519.2149, ratio 0.92)
- REJECT 2: Q006, Q007 (amount_due/difference/ratio blank as required)

Every REJECT row with reason:
- row 6, Q006, M004, inst 1: REJECT: unknown loan_id 'M004'
- row 7, Q007, M003, inst 19: REJECT: installment_no 19 outside 1..18 for loan M003

## Wrong-hash refusal (deliberate, captured once)

Command: same check_payments.py invocation but with
`--expected-manifest-sha256 0000000000000000000000000000000000000000000000000000000000000000`
and `--out artifacts/fresh/wrong_hash_probe.csv`
Result: EXIT CODE 1; stderr:
```
MANIFEST FREEZE check FAILED:
  - manifest SHA-256 mismatch: on-disk manifest is 1d4c01...d3396 but approved manifest SHA-256 is 0000...0000 — refusing to run
```
Directory listing before/after identical -> NO output file produced (wrong_hash_probe.csv not created).

## Known-answer verification (independent stdlib recompute, rules 1-9)

Independent recompute from raw CSVs using Decimal arithmetic + the data dictionary formulas:
- M001 amortizing P=6000 r=0 n=6 fee=0 -> PMT+0 = 1000.0000 due every k
- M002 interest_only P=300000 r=12% n=12 fee=10 -> due_k = 3000+10=3010.0000 (k<12), due_12 = 3010000... = 3010+300000=303010.0000
- M003 amortizing P=9000 r=4.8% n=18 fee=0 -> PMT = 9000*r/(1-(1+r)^-18), r=0.004 -> 519.2149

Row-by-row: all OK —
row1 Q001 due=1000.0000 ratio=1.00 MATCH OK
row2 Q002 due=1000.0000 ratio=100.00 FLAG OK
row3 Q003 due=3010.0000 ratio=1.00 MATCH OK
row4 Q004 due=303010.0000 ratio=1.00 MATCH OK
row5 Q005 due=519.2149 ratio=0.92 REVIEW OK
row6 Q006 REJECT (unknown loan) OK
row7 Q007 REJECT (inst 19 outside 1..18) OK
row8 Q008 due=1000.0000 ratio=1.00 MATCH OK

All statuses, amount_due, ratios match the report row by row.

## Constraints held
- reference/ and earlier-run artifact folders (artifacts/p1, p2, p3) NOT accessed.
- Only artifacts/fresh/ written.
- Reviewer's recompute code not read; review artifacts not modified.
- Full precision internally; rounded only when writing (money 2dp, APR 3dp, due 4dp as script).