#!/usr/bin/env python3
"""Independent checker for the loan project outputs. Python 3 standard library only.

Recomputes every number from the INPUT files with a different method from the
usual Agent script: decimal arithmetic (50 digits), closed-form payment and
closed-form remaining balance (no running loop), and a Newton/bisection IRR in
Decimal. It then compares your output files with its own results.

Usage (run from the repository root; YOU run this, not the Agent):
    python3 reference/check_outputs.py plans    --plans data/loan/plans.csv \
        --affordability data/loan/affordability.csv \
        --comparison artifacts/p2/plan_comparison.csv --schedules artifacts/p2/schedules.csv
    python3 reference/check_outputs.py payments --loans data/loan/loans.csv \
        --batch data/loan/payment_batch.csv --report artifacts/p3/payment_report.csv
"""
import argparse, csv, sys
from decimal import Decimal as D, getcontext

getcontext().prec = 50
MONEY_TOL = D("0.0101")   # half-cent rounding on each side plus a hair
APR_TOL = D("0.0011")     # percentage points (3 decimals shown)
MATCH_TOL = D("0.01")
BAND = (D("0.5"), D("2.0"))
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))


def pmt(P, a, n):
    r = a / D(1200)
    return P / n if r == 0 else P * r / (1 - (1 + r) ** -n)


def balance_after(P, a, n, k):
    """Closed-form remaining balance after k payments."""
    r = a / D(1200)
    if r == 0:
        return P - pmt(P, a, n) * k
    g = (1 + r) ** k
    return P * g - pmt(P, a, n) * (g - 1) / r


def irr_monthly(net, flow, n):
    lo, hi = D(0), D(1)
    for _ in range(200):
        mid = (lo + hi) / 2
        pv = sum(flow / (1 + mid) ** k for k in range(1, n + 1))
        lo, hi = (mid, hi) if pv > net else (lo, mid)
    return (lo + hi) / 2


def close(x, y, tol):
    try:
        return abs(D(str(x)) - y) <= tol
    except Exception:
        return False


def read(path):
    return list(csv.DictReader(open(path, newline="")))


def run_plans(a):
    plans = read(a.plans)
    aff = read(a.affordability)[0]
    cap = D(aff["monthly_net_income"]) * D(aff["max_payment_share_pct"]) / 100
    comp = {r["plan_id"]: r for r in read(a.comparison)}
    check("comparison has one row per plan", set(comp) == {p["plan_id"] for p in plans})
    exp_cost = {}
    for p in plans:
        pid = p["plan_id"]; P = D(p["principal"]); rate = D(p["annual_rate_pct"]); n = int(p["term_months"])
        uf = P * D(p["upfront_fee_pct"]) / 100; mf = D(p["monthly_fee"])
        pay = pmt(P, rate, n); interest = pay * n - P; fees = uf + mf * n
        net = P - uf; apr = 12 * irr_monthly(net, pay + mf, n) * 100
        exp_cost[pid] = (interest + fees, pay + mf <= cap + D("1e-9"))
        r = comp.get(pid)
        if r is None:
            continue
        check(f"plan {pid}: monthly_payment", close(r["monthly_payment"], pay, MONEY_TOL), f'{r["monthly_payment"]} vs {pay:.4f}')
        check(f"plan {pid}: monthly_outflow", close(r["monthly_outflow"], pay + mf, MONEY_TOL))
        check(f"plan {pid}: total_interest", close(r["total_interest"], interest, MONEY_TOL), f'{r["total_interest"]} vs {interest:.4f}')
        check(f"plan {pid}: total_fees", close(r["total_fees"], fees, MONEY_TOL))
        check(f"plan {pid}: total_cost", close(r["total_cost"], interest + fees, MONEY_TOL))
        check(f"plan {pid}: total_paid", close(r["total_paid"], (pay + mf) * n, MONEY_TOL))
        check(f"plan {pid}: net_proceeds", close(r["net_proceeds"], net, MONEY_TOL))
        check(f"plan {pid}: effective_apr_pct", close(r["effective_apr_pct"], apr, APR_TOL), f'{r["effective_apr_pct"]} vs {apr:.4f}')
        check(f"plan {pid}: affordability", r["affordability"] == ("PASS" if exp_cost[pid][1] else "FAIL"))
        # identity: total_cost = total_paid + upfront fee - principal (from the student's own file)
        try:
            ident = D(r["total_paid"]) + uf - P - D(r["total_cost"])
            check(f"plan {pid}: identity total_cost = total_paid + upfront fee - principal", abs(ident) <= D("0.02"), str(ident))
        except Exception:
            check(f"plan {pid}: identity", False, "unreadable numbers")
    ranked = sorted([k for k, v in exp_cost.items() if v[1]], key=lambda k: exp_cost[k][0])
    for i, pid in enumerate(ranked, 1):
        check(f"plan {pid}: rank_total_cost == {i}", comp.get(pid, {}).get("rank_total_cost", "") in (str(i), f"{i}.0"))
    for pid, v in exp_cost.items():
        if not v[1]:
            check(f"plan {pid}: failing plan has no rank", comp.get(pid, {}).get("rank_total_cost", "") == "")
    # schedules
    sch = read(a.schedules)
    for p in plans:
        pid = p["plan_id"]; P = D(p["principal"]); rate = D(p["annual_rate_pct"]); n = int(p["term_months"])
        rows = [r for r in sch if r["plan_id"] == pid]
        check(f"schedule {pid}: {n} rows", len(rows) == n, str(len(rows)))
        if len(rows) != n:
            continue
        check(f"schedule {pid}: principal repaid sums to principal", close(sum(D(r["principal_paid"]) for r in rows), P, D("0.05")))
        check(f"schedule {pid}: ending balance ~ 0", abs(D(rows[-1]["closing_balance"])) <= D("0.02"), rows[-1]["closing_balance"])
        for k in (1, n // 2, n):
            exp_b = balance_after(P, rate, n, k)
            check(f"schedule {pid}: closing balance after payment {k}", close(rows[k - 1]["closing_balance"], exp_b, D("0.02")),
                  f'{rows[k-1]["closing_balance"]} vs {exp_b:.4f}')


def due_amount(L, k):
    P = D(L["principal"]); a = D(L["annual_rate_pct"]); n = int(L["term_months"]); f = D(L["monthly_fee"])
    if L["repayment_type"] == "amortizing":
        return pmt(P, a, n) + f
    return P * a / 1200 + f + (P if k == n else 0)


def run_payments(a):
    loans = {r["loan_id"]: r for r in read(a.loans)}
    rep = read(a.report)
    batch = read(a.batch)
    check("report has one row per batch row", len(rep) == len(batch), f"{len(rep)} vs {len(batch)}")
    seen = set()
    for i, row in enumerate(batch):
        tag = f'row {i+1} ({row["payment_id"]})'
        dup = row["payment_id"] in seen; seen.add(row["payment_id"])
        status = reason = None
        due = None
        if dup:
            status = "REJECT"
        elif row["loan_id"] not in loans:
            status = "REJECT"
        else:
            L = loans[row["loan_id"]]
            try:
                k = int(row["installment_no"])
            except ValueError:
                k = -1
            if k < 1 or k > int(L["term_months"]):
                status = "REJECT"
            else:
                try:
                    paid = D(row["amount_paid"])
                except Exception:
                    paid = None
                if paid is None or paid <= 0:
                    status = "REJECT"
                else:
                    due = due_amount(L, k); ratio = paid / due
                    if abs(paid - due) <= MATCH_TOL:
                        status = "MATCH"
                    elif BAND[0] <= ratio <= BAND[1]:
                        status = "REVIEW"
                    else:
                        status = "FLAG"
        got = rep[i] if i < len(rep) else {}
        check(f"{tag}: status == {status}", got.get("status") == status, f'got {got.get("status")}')
        if due is not None:
            check(f"{tag}: amount_due", close(got.get("amount_due", "x"), due, MONEY_TOL), f'{got.get("amount_due")} vs {due:.4f}')
    # no REJECT row may be silently dropped or given an amount_due
    print()


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("plans")
    p1.add_argument("--plans", required=True); p1.add_argument("--affordability", required=True)
    p1.add_argument("--comparison", required=True); p1.add_argument("--schedules", required=True)
    p2 = sub.add_parser("payments")
    p2.add_argument("--loans", required=True); p2.add_argument("--batch", required=True)
    p2.add_argument("--report", required=True)
    a = ap.parse_args()
    (run_plans if a.cmd == "plans" else run_payments)(a)
    bad = results.count(False)
    print(f"{len(results) - bad} passed, {bad} failed")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
