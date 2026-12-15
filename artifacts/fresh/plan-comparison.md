# Plan Comparison - Stage 2

## Context

This comparison applies the calculation rules 1-8 of the data dictionary (monthly rate, level payment, schedule, totals, effective APR, affordability, rank) to the supplied repayment plans and affordability input. All values are **synthetic teaching data**, not real loans.

## Method

- Script: `scripts/compare_plans.py` (manifest-freeze gated)
- Command executed: `python3 compare_plans.py --plans data/loan_case2/plans.csv --affordability data/loan_case2/affordability.csv --out-dir artifacts/fresh/`
- Input check: all passed - unique plan IDs, principal > 0, rates >= 0, terms positive integers, fees >= 0, exactly one affordability row, all numbers parse.

## Comparison table

| Plan | Outflow ($/mo) | Total cost ($) | Effective APR (%) | Affordability | Rank |
|---|---|---|---|---|---|
| F Zero Promo | 1000.00 | 360.00 | 5.661 | FAIL | - |
| G City Bank | 534.35 | 1004.34 | 7.956 | PASS | 1 |
| H Long Term | 226.45 | 1647.29 | 5.207 | PASS | 2 |

## Observation

Among the PASS plans, the lowest **total cost** is G (City Bank) at $1004.34, while the lowest **effective APR** is H (Long Term) at 5.207% - these are NOT the same plan.
They differ: G repays over 24 months at 6.0% so it keeps interest and fees low despite a higher stated rate, while H carries a 5.0% rate (the lowest stated rate) but pays a 0% upfront fee, which pushes its effective APR above its nominal rate even though the rate itself stays the cheapest.
F (Zero Promo) FAILS affordability: its monthly outflow of $1000.00 exceeds the $900.00 cap (monthly income $3000.00 x 30.0%).

## Limitation

The data is synthetic with fixed nominal rates and monthly periods only; no day-count conventions, late fees, variable rates or prepayments are modeled.

## Agent Check

The Agent Check below is the script's own self-check, **not** independent verification.
- PASS: zero-rate fallback: PMT=P/n -> 166.666667 (expect 166.666667)
- PASS: per-plan invariants: F: sum(principal_paid)=12000.00 vs principal=12000.00, final balance=0.000000, total_cost-(total_paid+upfront-principal)=0.00e+00; G: sum(principal_paid)=12000.00 vs principal=12000.00, final balance=-0.000000, total_cost-(total_paid+upfront-principal)=0.00e+00; H: sum(principal_paid)=12000.00 vs principal=12000.00, final balance=-0.000000, total_cost-(total_paid+upfront-principal)=0.00e+00
- PASS: sensitivity (+1pp every rate): F: 360.00 -> 425.10 (up); G: 1004.34 -> 1134.50 (up); H: 1647.29 -> 1979.62 (up)
- PASS: negative rate copy rejected with: F: annual_rate_pct must be >= 0
- PASS: plan F: formula PMT=1000.00 vs plan_comparison.csv monthly_payment=1000.00

Overall: ALL CHECKS PASSED.
