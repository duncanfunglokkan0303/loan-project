# Project Plan — Loan Plans and Payment Check

## Project Goal

Develop a clear and reproducible workflow that helps a loan analyst:

- compare repayment plans on **total cost, effective annual rate and affordability**, so that fees and term length are not hidden behind a low stated rate;
- catch payments that do **not match the schedule**, such as a payment far larger than the interest that was due.

The design is meant to work with any loan file in the same format, not only the example data.

## Available Data

All values are **synthetic teaching data**: invented for this exercise, not real loans, borrowers or bank records. Amounts are in USD; percentages are plain numbers (`8.0` means 8.0%).

- `data/loan/plans.csv` — five repayment plans (A to E) for the same 20,000 USD loan request: annual rate, term in months, upfront fee as a percentage of principal, and a flat monthly fee.
- `data/loan/affordability.csv` — one borrower's monthly net income and the largest share of income allowed for the monthly outflow (cap here 800.00).
- `data/loan/loans.csv` — six existing loans, amortizing or interest-only, used by the payment checker.
- `data/loan/payment_batch.csv` — 21 payments to check; some are correct, some are wrong, and some are deliberately malformed (unknown loan, bad instalment number, blank or negative amount, repeated payment ID).
- `data/loan/data_dictionary.md` — field definitions, units, the calculation rules and the payment status rules. This is the method specification.

A second, different case exists in `data/loan_case2/` (three plans, three loans, eight payments, including a zero-rate plan) and is reserved for the fresh-run test in Stage 4.

## Expected Final Deliverable

A packaged, reusable Skill (`skills/loan-plan-payment-check/`) that runs the whole procedure on a fresh input case, together with the intermediate outputs produced along the way:

- `artifacts/p1/project-plan.md` — this written plan (Stage 1);
- `artifacts/p2/` — the plan comparison and schedules (Stage 2);
- `artifacts/p3/` — the payment report (Stage 3);
- the packaged Skill, verified on case 2 (Stage 4).

## Three Project Milestones

1. **Plan the project (Stage 1, current).** Write this plan; the student reviews it and saves it with Git. The Agent does not stage, commit or push anything.
2. **Compare the repayment plans (Stage 2, planned).** Write and run a script that builds the level monthly payment, a full repayment schedule, total interest, total fees, total cost, the effective annual rate from the monthly IRR on net proceeds, a pass/fail test against the affordability cap, and a ranking of passing plans by total cost. The student then runs an independent check against the reference checker.
3. **Check the payment batch (Stage 3, planned).** A Leader, a Worker and a separate Reviewer compare each payment with the amount that was due and assign one status per payment (`MATCH`, `REVIEW`, `FLAG` or `REJECT`), after the student approves the rules. Stage 4 then packages the procedure as a reusable Skill and runs it on case 2.

The plan comparison and the payment check are **planned work**; no calculation has been run and no result has been obtained yet.

## One Data Limitation

The data is synthetic, fixed-rate, monthly-period only: no day-count conventions, late fees, prepayments, variable rates, taxes or currencies are covered, and loan start dates are not supplied (payment dates are informational and are not checked against a schedule). Also, the checker detects unusual payments but does not explain why an error happened and would not by itself prevent one.

## Next Action

The student reviews this plan and saves it with Git. When approved, proceed to Stage 2: write and run the plan-comparison script into `artifacts/p2/`, then run the independent check provided in the repository.
