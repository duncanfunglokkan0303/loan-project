# Loan Project Data Pack — Data Dictionary

**All values are synthetic teaching data.** They are invented for this exercise, are not real
loans, borrowers or bank records, and must not be used as financial advice. Amounts are in USD.
Percentages are stored as plain numbers (`8.0` means 8.0%) without a `%` sign.

## plans.csv — Part 1 input (5 repayment plans for the same loan request)
| Column | Meaning |
|---|---|
| plan_id | Unique ID (A–E) |
| plan_name | Label |
| principal | Amount borrowed (all plans: 20,000) |
| annual_rate_pct | Nominal annual interest rate, compounded monthly (monthly rate = annual / 12) |
| term_months | Number of equal monthly instalments |
| upfront_fee_pct | One-off fee as % of principal, **deducted from the cash received** (net proceeds = principal − fee); interest is still charged on the full principal |
| monthly_fee | Flat fee added to every instalment; it does **not** reduce the balance |

## affordability.csv — Part 1 input
| Column | Meaning |
|---|---|
| borrower_id | Borrower label |
| monthly_net_income | Monthly net income (USD) |
| max_payment_share_pct | Largest share of income allowed for the monthly outflow. Cap = income × share / 100 (here 800.00) |

## loans.csv — Part 2 input (6 existing loans)
| Column | Meaning |
|---|---|
| loan_id | Unique ID |
| repayment_type | `amortizing` (level payment) or `interest_only` (interest each month, principal repaid with the last instalment) |
| principal, annual_rate_pct, term_months, monthly_fee | As above |

## payment_batch.csv — Part 2 input (21 payments to check; one row is deliberately malformed)
| Column | Meaning |
|---|---|
| payment_id | Payment reference. A repeated ID is a duplicate |
| loan_id | Loan paid |
| installment_no | Which instalment the payment is for (1..term_months) |
| payment_date | ISO date, informational only. No loan start dates are supplied, so dates are **not** checked against the schedule |
| amount_paid | Amount actually sent. May be blank or invalid in some rows on purpose |

## Calculation rules (the "method" for the Agent)
1. **Monthly rate** r = annual_rate_pct / 12 / 100.
2. **Level payment** PMT = P × r / (1 − (1 + r)^−n). If r = 0, PMT = P / n.
3. **Schedule** each period: interest = opening balance × r; principal paid = PMT − interest;
   closing balance = opening balance − principal paid. Keep full precision; round only for display.
4. **Total interest** = PMT × n − P. **Total fees** = upfront fee + monthly_fee × n.
   **Total cost** = total interest + total fees.
5. **Monthly outflow** = PMT + monthly_fee. **Total paid** = outflow × n (upfront fee excluded).
   Identity: total cost = total paid + upfront fee − principal.
6. **Effective APR** = 12 × m, where m is the monthly IRR solving
   net proceeds = Σ outflow / (1 + m)^k for k = 1..n. State it as a nominal annual rate with monthly compounding.
7. **Affordability** PASS if monthly outflow ≤ cap, otherwise FAIL.
8. **Rank** the PASS plans by total cost (1 = lowest). FAIL plans get no rank.
9. **Amount due** for loan instalment k:
   - amortizing: PMT + monthly_fee for every k;
   - interest_only: P × r + monthly_fee for k < n; P × r + monthly_fee + P for k = n.
10. **Payment status** (checked in this order, first match wins):
    - `REJECT` — second or later occurrence of a payment_id; unknown loan_id; installment_no outside 1..term_months; amount blank, non-numeric, zero or negative. No amount due is computed.
    - `MATCH` — |paid − due| ≤ 0.01.
    - `REVIEW` — not a match, and 0.5 ≤ paid/due ≤ 2.0.
    - `FLAG` — paid/due above 2.0 or below 0.5.

## Limitations
Synthetic data, fixed rates, monthly periods only. No day-count conventions, late fees, prepayments,
variable rates, taxes or currency. The 0.5–2.0 band and the 0.01 tolerance are teaching choices,
not industry standards. The Revlon-style row (P009: 114.49× the amount due) copies only the scale of
the 2020 Citibank error; it is not a reconstruction of the real loan.
