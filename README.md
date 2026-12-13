# Loan Plans and Payment Check

This repository is a small Finance × AI project built with WorkSwarm (JiuwenSwarm). It has two connected parts, both run on **synthetic** data:

1. **Plan comparer.** Compare repayment plans with different rates, fees, terms and an affordability limit.
2. **Payment checker.** Compare each payment in a batch with the amount that was due, and flag unusual differences.

The project begins with a written plan (Stage 1). Later stages use the same repository to run a bounded calculation with an Agent, check it independently, review a payment batch with a separate Reviewer, and package the procedure as a reusable Skill.

## Project Goal

Develop a clear and reproducible workflow that helps a loan analyst:

- compare repayment plans on **total cost, effective annual rate and affordability**, so that fees and term length are not hidden behind a low stated rate;
- catch payments that do **not match the schedule**, such as a payment far larger than the interest that was due.

The design is meant to work with any loan file in the same format, not only the example data.

## Why This Problem

In August 2020 Citibank, acting as loan agent for Revlon's lenders, meant to send about $7.8 million of interest and wired about $893 million, roughly 114 times the intended amount. Source: court opinion *In re Citibank August 11, 2020 Wire Transfers* (S.D.N.Y., February 2021): <https://www.insurancejournal.com/app/uploads/2021/02/citibank-revlon-ruling.pdf>.

This project copies only the **scale** of that error in one synthetic payment. It does not reconstruct the real loan, explain the bank's internal cause, or take a position on the legal outcome. Check the later court history yourself before stating any legal conclusion.

## Repository Contents

```text
.
├── README.md
├── LICENSE
├── data/
│   ├── loan/                      case 1 inputs (use for the main work)
│   │   ├── plans.csv
│   │   ├── affordability.csv
│   │   ├── loans.csv
│   │   ├── payment_batch.csv
│   │   └── data_dictionary.md
│   └── loan_case2/                case 2 inputs (fresh-run test in Stage 4 only)
│       ├── plans.csv
│       ├── affordability.csv
│       ├── loans.csv
│       └── payment_batch.csv
├── reference/                     answer key and independent checker (see "Reference folder")
│   ├── reference_calc.py
│   ├── check_outputs.py
│   ├── expected/
│   └── expected_case2/
└── artifacts/
    └── p1/                        Stage 1 output
```

## Stage 1 Output

During Stage 1, the Agent creates:

```text
artifacts/p1/project-plan.md
```

The student reviews the file and then saves it with Git. The Agent must not stage, commit or push anything.

## Stage 1 Task: Create the Initial Project Plan

Use this README and `data/loan/data_dictionary.md` to create `artifacts/p1/project-plan.md` in English with these six Markdown headings:

1. `## Project Goal`
2. `## Available Data`
3. `## Expected Final Deliverable`
4. `## Three Project Milestones`
5. `## One Data Limitation`
6. `## Next Action`

Requirements for the plan:

- State that the data is synthetic teaching data.
- Describe the plan comparison and the payment check as **planned work**. Do not claim any calculation has already been run or any result already obtained.
- Use only facts found in this repository. If something is not stated here, do not invent it.

### Acceptance Check

- The file exists at the exact path above.
- All six headings are present and consistent with the repository contents (five plans, six loans, 21 payment rows in case 1; USD).
- No existing file is modified and no unrelated file is created.
- No API key, GitHub token, password or other credential appears in the output.
- The Agent does not run a Git command that changes files, staging, commits, branches or remotes.
- The Agent does not open or quote anything in `reference/`.

## Data Pack (Synthetic)

All values are invented for teaching. They are not real loans, borrowers or bank records. Amounts are in USD; percentages are plain numbers (`8.0` means 8.0%).

| File | What it contains |
|---|---|
| [plans.csv](data/loan/plans.csv) | Five repayment plans (A to E) for the same 20,000 USD loan request: annual rate, term in months, upfront fee as a percentage of principal, and a flat monthly fee. |
| [affordability.csv](data/loan/affordability.csv) | One borrower's monthly net income and the largest share of income allowed for the monthly outflow. |
| [loans.csv](data/loan/loans.csv) | Six existing loans, amortizing or interest-only, used by the payment checker. |
| [payment_batch.csv](data/loan/payment_batch.csv) | 21 payments to check. Some are correct, some are wrong, and some are deliberately malformed (unknown loan, bad instalment number, blank or negative amount, repeated payment ID). |
| [data_dictionary.md](data/loan/data_dictionary.md) | Field definitions, units, the calculation rules and the payment status rules. This is the method specification. |

`data/loan_case2/` holds a second, different case (three plans, three loans, eight payments, including a zero-rate plan). Use it only for the fresh-run test in Stage 4, not for the main work.

Not covered by the data pack: day-count conventions, late fees, prepayments, variable rates, taxes, currencies, and loan start dates (payment dates are informational and are not checked against a schedule).

## Method in Brief

The full rules are in `data/loan/data_dictionary.md`. In outline:

- **Part 1:** level monthly payment, a full repayment schedule, total interest, total fees, total cost, effective annual rate from the monthly internal rate of return on net proceeds (principal minus upfront fee), a pass or fail test against the affordability cap, and a ranking of passing plans by total cost.
- **Part 2:** the amount due for each loan instalment (level payment for amortizing loans; interest each month plus the principal in the last month for interest-only loans), then one status per payment: `MATCH`, `REVIEW`, `FLAG` or `REJECT`.
- Keep full precision while calculating. Round only for display or when writing files.

## Planned Stages

| Stage | What happens | Planned output |
|---|---|---|
| 1 Plan | One Agent writes a project plan. | `artifacts/p1/project-plan.md` |
| 2 Compare plans | One Agent writes and runs a script, then the student runs an independent check. | `artifacts/p2/` |
| 3 Check payments | A Leader, a Worker and a separate Reviewer check the payment batch; the student approves the rules before the run. | `artifacts/p3/` |
| 4 Package | The procedure is packaged as a reusable Skill and run on case 2. | `skills/loan-plan-payment-check/` |

These are plans, not completed work.

## Reference Folder (for the human, not the Agent)

`reference/` holds an answer key and an independent checker so that the student can verify results:

- `reference_calc.py` produces the expected outputs with a standard float method.
- `check_outputs.py` recomputes every result from the **input files** with a different method (50-digit decimal arithmetic, closed-form balances, its own IRR solver) and compares them with the student's output files.
- `expected/` and `expected_case2/` hold the reference outputs.

**Agents must not open, read, quote or run anything in `reference/`** while planning or building. The student runs the checker after the Agent has finished, for example:

```bash
python3 reference/check_outputs.py plans \
  --plans data/loan/plans.csv --affordability data/loan/affordability.csv \
  --comparison artifacts/p2/plan_comparison.csv --schedules artifacts/p2/schedules.csv

python3 reference/check_outputs.py payments \
  --loans data/loan/loans.csv --batch data/loan/payment_batch.csv \
  --report artifacts/p3/payment_report.csv
```

When the procedure is packaged as a Skill, copy `check_outputs.py` for reuse but do not copy the expected-answer CSVs.

## Data Notice

The values in this repository are illustrative teaching inputs, not real loans or market observations. They must not be used as financial advice or as the basis for a real borrowing, lending or payment decision. The 0.01 tolerance and the 0.5 to 2.0 review band in the data dictionary are teaching choices, not industry standards.

## Limitations

- Synthetic data only; fixed-rate loans with monthly periods.
- The checker detects unusual payments. It does not explain why an error happened and would not by itself prevent one.
- An independent check shows agreement between two implementations of the same definitions. It does not prove the definitions suit a real lender.

## Attribution and AI Assistance

- The repository structure and the staged workflow (plan, calculate and check, review with a Reviewer, package) are adapted from the course teaching repository `congw729/finance-ai-mini-demo` (Apache-2.0), used for the HKUST Finance with AI Agents course.
- The synthetic data pack, the data dictionary, the reference calculation and the independent checker were drafted with AI assistance (Claude) and then checked by running the independent checker on the reference outputs.
- Agent runs in WorkSwarm are recorded in the project artifacts; model-written text is separate from measured results.

Author: Fung Lok Kan (IEDA4000H final project).

## Community Link

Developed with WorkSwarm, the desktop app of the open-source JiuwenSwarm project: <https://github.com/openJiuwen-ai/jiuwenswarm>

## License

The code and teaching materials are available under the Apache License 2.0. See `LICENSE`.
