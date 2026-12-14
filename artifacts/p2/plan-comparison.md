# Plan Comparison - Stage 2

## Context

This comparison follows the Stage 1 plan in `artifacts/p1/project-plan.md` for the same 20,000 USD loan request, using the synthetic teaching data in `data/loan/plans.csv` and `data/loan/affordability.csv`. All values are **synthetic data**, not real loans.

## Method

- Script: `artifacts/p2/compare_plans.py`
- Command executed: `python3 compare_plans.py --plans data/loan/plans.csv --affordability data/loan/affordability.csv --out-dir artifacts/p2`
- Input check: all passed - five unique plan IDs (A-E), principal > 0, rates >= 0, terms positive integers, fees >= 0, exactly one affordability row (B00), all numbers parse.

## Comparison table

| Plan | Outflow ($/mo) | Total cost ($) | Effective APR (%) | Affordability | Rank |
|---|---|---|---|---|---|
| A Bank Standard | 626.73 | 2762.18 | 8.684 | PASS | 1 |
| B Credit Union | 478.92 | 3388.39 | 8.047 | PASS | 3 |
| C Online Lender | 387.02 | 4021.39 | 7.751 | PASS | 4 |
| D Fintech Short | 918.29 | 2038.96 | 9.500 | FAIL | - |
| E Promo Low Rate | 367.43 | 3245.71 | 6.453 | PASS | 2 |

## Observation

Among the PASS plans, the lowest **total cost** is A (Bank Standard) at $2762.18, while the lowest **effective APR** is E (Promo Low Rate) at 6.453% - these are NOT the same plan.
They differ: A repays over 36 months at 8.0% so it keeps interest and fees low despite a higher stated rate, while E carries a 3.9% rate (the lowest stated rate) but pays a 6% upfront fee, which pushes its effective APR above its nominal rate even though the rate itself stays the cheapest.
D (Fintech Short) FAILS affordability: its monthly outflow of $918.29 exceeds the $800.00 cap (monthly income $4000.00 x 20.0%).

## Limitation

The data is synthetic with fixed nominal rates and monthly periods only; no day-count conventions, late fees, variable rates or prepayments are modeled.

## Agent Check

The Agent Check below is the script's own self-check, **not** independent verification.
- PASS: known answer: PMT=888.49 (expect 888.49), total interest=661.85 (expect 661.85)
- PASS: per-plan invariants: A: sum(principal_paid)=20000.00 vs principal=20000.00, final balance=-0.000000, total_cost-(total_paid+upfront-principal)=0.00e+00; B: sum(principal_paid)=20000.00 vs principal=20000.00, final balance=0.000000, total_cost-(total_paid+upfront-principal)=0.00e+00; C: sum(principal_paid)=20000.00 vs principal=20000.00, final balance=0.000000, total_cost-(total_paid+upfront-principal)=0.00e+00; D: sum(principal_paid)=20000.00 vs principal=20000.00, final balance=-0.000000, total_cost-(total_paid+upfront-principal)=0.00e+00; E: sum(principal_paid)=20000.00 vs principal=20000.00, final balance=-0.000000, total_cost-(total_paid+upfront-principal)=0.00e+00
- PASS: sensitivity (+1pp every rate): A: 2762.18 -> 3095.81 (up); B: 3388.39 -> 3836.41 (up); C: 4021.39 -> 4579.38 (up); D: 2038.96 -> 2260.50 (up); E: 3245.71 -> 3790.54 (up)
- PASS: negative rate copy rejected with: A: annual_rate_pct must be >= 0
- PASS: plan A: formula PMT=626.73 vs plan_comparison.csv monthly_payment=626.73

Overall: ALL CHECKS PASSED.
