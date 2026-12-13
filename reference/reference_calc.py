#!/usr/bin/env python3
"""Reference calculation (float, iterative schedules). Python 3 standard library only.

Produces the expected outputs for the synthetic loan data pack. This is the
instructor-style answer key. Run from the pack root:

    python3 reference/reference_calc.py
    python3 reference/reference_calc.py --data-dir data/loan_case2 --out-dir reference/expected_case2
"""
import argparse, csv, math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXP = ROOT / "reference" / "expected"
DATA = ROOT / "data" / "loan"
TOL_MATCH = 0.01      # dollars
REVIEW_BAND = (0.5, 2.0)  # paid/due ratio inside this band (but not a match) -> REVIEW


def pmt(p, annual_pct, n):
    r = annual_pct / 1200.0
    return p / n if r == 0 else p * r / (1 - (1 + r) ** -n)


def schedule(p, annual_pct, n, fee):
    """Iterative amortization schedule at full precision."""
    r = annual_pct / 1200.0
    pay = pmt(p, annual_pct, n)
    bal, rows = p, []
    for k in range(1, n + 1):
        interest = bal * r
        princ = pay - interest
        rows.append((k, bal, interest, princ, fee, pay + fee, bal - princ))
        bal -= princ
    return pay, rows


def irr_monthly(net, flow, n):
    """Bisection for r with net = sum flow/(1+r)^k, k=1..n."""
    lo, hi = 0.0, 1.0
    for _ in range(300):
        mid = (lo + hi) / 2
        pv = sum(flow / (1 + mid) ** k for k in range(1, n + 1))
        lo, hi = (mid, hi) if pv > net else (lo, mid)
    return (lo + hi) / 2


def part1():
    plans = list(csv.DictReader(open(DATA / "plans.csv")))
    aff = list(csv.DictReader(open(DATA / "affordability.csv")))[0]
    cap = float(aff["monthly_net_income"]) * float(aff["max_payment_share_pct"]) / 100
    out, sched = [], []
    for pl in plans:
        P = float(pl["principal"]); a = float(pl["annual_rate_pct"]); n = int(pl["term_months"])
        uf = P * float(pl["upfront_fee_pct"]) / 100; mf = float(pl["monthly_fee"])
        pay, rows = schedule(P, a, n, mf)
        interest = pay * n - P
        fees = uf + mf * n
        total_paid = (pay + mf) * n
        net = P - uf
        apr = 12 * irr_monthly(net, pay + mf, n) * 100
        out.append(dict(plan_id=pl["plan_id"], plan_name=pl["plan_name"], principal=P, annual_rate_pct=a,
                        term_months=n, monthly_payment=pay, monthly_outflow=pay + mf,
                        total_interest=interest, total_fees=fees, total_cost=interest + fees,
                        total_paid=total_paid, net_proceeds=net, effective_apr_pct=apr,
                        affordability="PASS" if pay + mf <= cap + 1e-9 else "FAIL"))
        for k, ob, i, pr, f, tot, cb in rows:
            sched.append((pl["plan_id"], k, ob, i, pr, f, tot, cb))
    passing = sorted([o for o in out if o["affordability"] == "PASS"], key=lambda o: o["total_cost"])
    for rank, o in enumerate(passing, 1):
        o["rank_total_cost"] = rank
    return out, sched, cap


def due_amount(loan, k):
    P = float(loan["principal"]); a = float(loan["annual_rate_pct"]); n = int(loan["term_months"])
    f = float(loan["monthly_fee"]); r = a / 1200
    if loan["repayment_type"] == "amortizing":
        return pmt(P, a, n) + f
    return P * r + f + (P if k == n else 0.0)


def part2():
    loans = {r["loan_id"]: r for r in csv.DictReader(open(DATA / "loans.csv"))}
    seen, out = set(), []
    for i, row in enumerate(csv.DictReader(open(DATA / "payment_batch.csv")), 1):
        pid, lid = row["payment_id"], row["loan_id"]
        res = dict(row_no=i, payment_id=pid, loan_id=lid, installment_no=row["installment_no"],
                   amount_paid=row["amount_paid"], amount_due="", difference="", ratio="")
        reason = None
        if pid in seen:
            reason = "duplicate payment_id"
        seen.add(pid)
        if reason is None and lid not in loans:
            reason = "unknown loan_id"
        if reason is None:
            try:
                k = int(row["installment_no"])
            except ValueError:
                k = -1
            if k < 1 or k > int(loans[lid]["term_months"]):
                reason = "installment_no outside 1..term"
        if reason is None:
            try:
                paid = float(row["amount_paid"])
                if paid <= 0:
                    reason = "non-positive amount"
            except ValueError:
                reason = "missing or non-numeric amount"
        if reason:
            res.update(status="REJECT", reason=reason)
        else:
            d = due_amount(loans[lid], k)
            diff, ratio = paid - d, paid / d
            res.update(amount_due=d, difference=diff, ratio=ratio)
            if abs(diff) <= TOL_MATCH:
                res.update(status="MATCH", reason="within $0.01 of amount due")
            elif REVIEW_BAND[0] <= ratio <= REVIEW_BAND[1]:
                res.update(status="REVIEW", reason="differs from amount due; ratio inside 0.5-2.0")
            else:
                res.update(status="FLAG", reason="ratio outside 0.5-2.0")
        out.append(res)
    return out


def fmt(v, nd=2):
    return f"{v:.{nd}f}" if isinstance(v, float) else v


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-dir", default=str(DATA))
    ap.add_argument("--out-dir", default=str(EXP))
    args = ap.parse_args()
    DATA, EXP = Path(args.data_dir), Path(args.out_dir)
    EXP.mkdir(parents=True, exist_ok=True)
    plans, sched, cap = part1()
    cols = ["plan_id", "plan_name", "principal", "annual_rate_pct", "term_months", "monthly_payment",
            "monthly_outflow", "total_interest", "total_fees", "total_cost", "total_paid",
            "net_proceeds", "effective_apr_pct", "affordability", "rank_total_cost"]
    with open(EXP / "plan_comparison.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(cols)
        for o in plans:
            w.writerow([fmt(o.get(c, ""), 3 if c == "effective_apr_pct" else 2) if c != "term_months" else o[c] for c in cols])
    with open(EXP / "schedules.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["plan_id", "period", "opening_balance", "interest", "principal_paid",
                                       "monthly_fee", "payment_total", "closing_balance"])
        for s in sched:
            w.writerow([s[0], s[1]] + [f"{x:.2f}" for x in s[2:]])
    rep = part2()
    with open(EXP / "payment_report.csv", "w", newline="") as f:
        cols2 = ["row_no", "payment_id", "loan_id", "installment_no", "amount_paid", "amount_due",
                 "difference", "ratio", "status", "reason"]
        w = csv.writer(f, lineterminator="\n"); w.writerow(cols2)
        for r in rep:
            w.writerow([fmt(r[c], 4 if c == "ratio" else 2) for c in cols2])
    print(f"cap = {cap:.2f}")
    for o in plans:
        print(o["plan_id"], f'{o["monthly_outflow"]:.2f} {o["total_interest"]:.2f} {o["total_fees"]:.2f} {o["total_cost"]:.2f} {o["effective_apr_pct"]:.3f}', o["affordability"], o.get("rank_total_cost"))
    for r in rep:
        print(r["row_no"], r["payment_id"], r["loan_id"], r["installment_no"], r["amount_paid"], fmt(r["amount_due"]), fmt(r["ratio"], 4), r["status"], r["reason"])
