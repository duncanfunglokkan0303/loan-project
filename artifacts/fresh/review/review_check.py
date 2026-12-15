#!/usr/bin/env python3
"""Independent recompute + row-by-row review of Stage 2/3 outputs (fresh loan_case2 run).

Independent Reviewer method (DIFFERENT from the Worker):
  - decimal arithmetic at high precision (Decimal, prec=60)
  - closed-form level payment PMT = P*r/(1-(1+r)^-n), r = a/1200, zero-rate fallback P/n
  - closed-form remaining balance B_k = P*(1+r)^k - PMT*((1+r)^k - 1)/r  (no running loop)
  - IRR via bisection on Decimal for the effective APR
  - every batch row's amount_due/status re-derived from loans.csv + payment_batch.csv + rules.json

This script NEVER imports or runs the Worker's scripts (compare_plans.py / check_payments.py).

Reproduction (from project root /Users/lokkanfung/Documents/loan-project):
    python3 artifacts/fresh/review/review_check.py --cmd plans --plans data/loan_case2/plans.csv
        --affordability data/loan_case2/affordability.csv --comparison artifacts/fresh/plan_comparison.csv
        --schedules artifacts/fresh/schedules.csv --rules artifacts/fresh/rules.json
        --manifest artifacts/fresh/manifest.json --out artifacts/fresh/review
    python3 artifacts/fresh/review/review_check.py --cmd payments --loans data/loan_case2/loans.csv
        --batch data/loan_case2/payment_batch.csv --report artifacts/fresh/payment_report.csv
        --rules artifacts/fresh/rules.json --manifest artifacts/fresh/manifest.json
        --out artifacts/fresh/review
"""
import argparse
import csv
import hashlib
import json
import os
import sys
from decimal import Decimal as D, getcontext

getcontext().prec = 60

MONEY_TOL = D("0.0101")   # half-cent display rounding on both sides + hair
APR_TOL = D("0.0011")     # percentage points (report shows 3 decimals)
MATCH_TOL = D("0.01")     # frozen tolerance (rules.json)
BAND = (D("0.5"), D("2.0"))
CAP_EPS = D("1e-9")

results = []


def check(ok, name, detail=""):
    results.append(ok)
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


# ---------- closed-form primitives ----------

def monthly_rate(annual_pct):
    return D(str(annual_pct)) / D(1200)


def level_payment(P, annual_pct, n):
    """Closed-form level payment, full precision. r=0 fallback P/n."""
    r = monthly_rate(annual_pct)
    P = D(str(P))
    n = int(n)
    if r == 0:
        return P / n
    return P * r / (1 - (1 + r) ** -n)


def balance_after(P, annual_pct, n, k):
    """Closed-form remaining balance after k level payments (amortizing)."""
    r = monthly_rate(annual_pct)
    P = D(str(P))
    k = int(k)
    if r == 0:
        return P - level_payment(P, annual_pct, n) * k
    pmt = level_payment(P, annual_pct, n)
    g = (1 + r) ** k
    return P * g - pmt * (g - 1) / r


def irr_monthly(net, flow, n):
    """Monthly IRR m solving net = sum_{k=1..n} flow/(1+m)^k, via bisection in Decimal."""
    net = D(str(net))
    flow = D(str(flow))
    n = int(n)
    lo, hi = D(0), D(1)
    for _ in range(200):
        mid = (lo + hi) / 2
        pv = sum(flow / (1 + mid) ** k for k in range(1, n + 1))
        if pv > net:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def close_str(x, y, tol):
    """Compare the CSV's string value against a Decimal expectation within tol."""
    try:
        return abs(D(str(x)) - y) <= tol
    except Exception:
        return False


# ---------- Stage 3: payment batch ----------

def due_amount(loan, k):
    """Rules 9-10 amount due for installment k of a loan row."""
    P = D(str(loan["principal"]))
    a = D(str(loan["annual_rate_pct"]))
    n = int(loan["term_months"])
    fee = D(str(loan["monthly_fee"]))
    if loan["repayment_type"] == "amortizing":
        return level_payment(P, a, n) + fee
    # interest_only: interest each month; principal repaid with the last installment
    interest = P * a / D(1200)
    return interest + fee + (P if k == n else D(0))


def review_payments(args):
    loans = {r["loan_id"]: r for r in read_csv(args.loans)}
    batch = read_csv(args.batch)
    report = read_csv(args.report)

    check(len(report) == len(batch), "report has one row per batch row",
          f"{len(report)} vs {len(batch)}")
    if len(report) != len(batch):
        print("REVIEW ABORTED: row count mismatch")
        return

    # hash inputs against frozen manifest
    if args.manifest:
        mf = json.load(open(args.manifest))
        for key, path in (("batch", args.batch), ("loans", args.loans)):
            h = sha256_file(path)
            check(h == mf["files"][key], f"manifest hash ok: {key}",
                  f"got {h[:12]}... want {mf['files'][key][:12]}...")

    seen = set()
    detail_lines = []
    for i, row in enumerate(batch):
        pid = row["payment_id"]
        tag = f"row {i+1} ({pid})"
        # --- independent re-derivation ---
        due = None
        status = None
        reason = ""
        if pid in seen:
            status, reason = "REJECT", "duplicate payment_id (2nd+ occurrence)"
        elif row["loan_id"] not in loans:
            status, reason = "REJECT", f"unknown loan_id '{row['loan_id']}'"
        else:
            L = loans[row["loan_id"]]
            try:
                k = int(row["installment_no"])
            except (TypeError, ValueError):
                k = -1
            if k < 1 or k > int(L["term_months"]):
                status, reason = "REJECT", \
                    f"installment_no {row['installment_no']} outside 1..{L['term_months']}"
            else:
                try:
                    paid = D(row["amount_paid"])
                    if paid <= 0:
                        raise ValueError
                except Exception:
                    status, reason = "REJECT", "amount_paid blank/non-numeric/zero/negative"
                else:
                    due = due_amount(L, k)
                    ratio = paid / due
                    if abs(paid - due) <= MATCH_TOL:
                        status, reason = "MATCH", "|paid-due| <= 0.01"
                    elif BAND[0] <= ratio <= BAND[1]:
                        status, reason = "REVIEW", "0.5 <= paid/due <= 2.0"
                    else:
                        status, reason = "FLAG", "paid/due outside 0.5..2.0"
        seen.add(pid)

        # --- compare against Worker report ---
        got = report[i]
        ok_status = got.get("status") == status
        check(ok_status, f"{tag}: status == {status}", f"got {got.get('status')!r}")

        # REJECT rows: amount_due/difference/ratio must be blank in the report
        if status == "REJECT":
            for col in ("amount_due", "difference", "ratio"):
                blank = got.get(col, "").strip() == ""
                check(blank, f"{tag}: REJECT col '{col}' blank", f"got {got.get(col)!r}")
        else:
            ok_due = close_str(got.get("amount_due"), due, MONEY_TOL)
            check(ok_due, f"{tag}: amount_due", f"{got.get('amount_due')} vs {due:.4f}")
            paid = D(row["amount_paid"])
            exp_diff = paid - due
            exp_ratio = paid / due
            if not close_str(got.get("difference"), exp_diff, D("0.02")):
                check(False, f"{tag}: difference", f"{got.get('difference')} vs {exp_diff:.4f}")
            else:
                check(True, f"{tag}: difference")
            if not close_str(got.get("ratio"), exp_ratio, D("0.005")):
                check(False, f"{tag}: ratio", f"{got.get('ratio')} vs {exp_ratio:.4f}")
            else:
                check(True, f"{tag}: ratio")

        # detail line for results file
        due_s = "" if due is None else f"{due:.4f}"
        diff_s = "" if due is None else f"{paid - due:.4f}"
        ratio_s = "" if due is None else f"{(paid / due):.4f}"
        detail_lines.append(
            [str(i + 1), pid, row["loan_id"], row["installment_no"], row["amount_paid"],
             due_s, diff_s, ratio_s, status, reason])

    # write per-row detail file
    if args.out:
        outpath = os.path.join(args.out, "stage3_per_row.csv")
        with open(outpath, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["row_no", "payment_id", "loan_id", "installment_no",
                        "amount_paid", "amount_due(review)", "difference(review)",
                        "ratio(review)", "status(review)", "reason(review)"])
            w.writerows(detail_lines)
        print(f"wrote {outpath}")


# ---------- Stage 2: plan comparison ----------

def review_plans(args):
    plans = read_csv(args.plans)
    aff = read_csv(args.affordability)[0]
    cap = D(str(aff["monthly_net_income"])) * D(str(aff["max_payment_share_pct"])) / D(100)
    comp = {r["plan_id"]: r for r in read_csv(args.comparison)}

    if args.manifest:
        mf = json.load(open(args.manifest))
        for key, path in (("plans", args.plans), ("affordability", args.affordability)):
            h = sha256_file(path)
            check(h == mf["files"][key], f"manifest hash ok: {key}",
                  f"got {h[:12]}... want {mf['files'][key][:12]}...")

    check(set(comp) == {p["plan_id"] for p in plans}, "comparison has one row per plan")

    expected = {}  # plan_id -> (total_cost, affordable)
    for p in plans:
        pid = p["plan_id"]
        P = D(str(p["principal"]))
        rate = D(str(p["annual_rate_pct"]))
        n = int(p["term_months"])
        uf = P * D(str(p["upfront_fee_pct"])) / D(100)   # deducted from cash received
        mf = D(str(p["monthly_fee"]))
        pmt = level_payment(P, rate, n)
        interest = pmt * n - P
        fees = uf + mf * n
        cost = interest + fees
        outflow = pmt + mf
        net = P - uf
        apr = D(12) * irr_monthly(net, outflow, n) * D(100)
        affordable = outflow <= cap + CAP_EPS
        expected[pid] = (cost, affordable)

        r = comp.get(pid)
        if r is None:
            continue
        check(close_str(r.get("monthly_payment"), pmt, MONEY_TOL),
              f"plan {pid}: monthly_payment", f"{r.get('monthly_payment')} vs {pmt:.4f}")
        check(close_str(r.get("monthly_outflow"), outflow, MONEY_TOL),
              f"plan {pid}: monthly_outflow", f"{r.get('monthly_outflow')} vs {outflow:.4f}")
        check(close_str(r.get("total_interest"), interest, MONEY_TOL),
              f"plan {pid}: total_interest", f"{r.get('total_interest')} vs {interest:.4f}")
        check(close_str(r.get("total_fees"), fees, MONEY_TOL),
              f"plan {pid}: total_fees", f"{r.get('total_fees')} vs {fees:.4f}")
        check(close_str(r.get("total_cost"), cost, MONEY_TOL),
              f"plan {pid}: total_cost", f"{r.get('total_cost')} vs {cost:.4f}")
        check(close_str(r.get("total_paid"), outflow * n, MONEY_TOL),
              f"plan {pid}: total_paid", f"{r.get('total_paid')} vs {outflow*n:.4f}")
        check(close_str(r.get("net_proceeds"), net, MONEY_TOL),
              f"plan {pid}: net_proceeds", f"{r.get('net_proceeds')} vs {net:.4f}")
        check(close_str(r.get("effective_apr_pct"), apr, APR_TOL),
              f"plan {pid}: effective_apr_pct", f"{r.get('effective_apr_pct')} vs {apr:.4f}")
        check(r.get("affordability") == ("PASS" if affordable else "FAIL"),
              f"plan {pid}: affordability", f"got {r.get('affordability')!r}")
        # identity: total_cost = total_paid + upfront fee - principal
        try:
            ident = D(str(r.get("total_paid"))) + uf - P - D(str(r.get("total_cost")))
            check(abs(ident) <= D("0.02"),
                  f"plan {pid}: identity total_cost = total_paid + upfront - principal", str(ident))
        except Exception:
            check(False, f"plan {pid}: identity", "unreadable numbers")

    # ranking of PASS plans by total cost (rule 8); FAIL plans get no rank
    ranked = sorted([k for k, v in expected.items() if v[1]], key=lambda k: expected[k][0])
    for i, pid in enumerate(ranked, 1):
        got_rank = comp.get(pid, {}).get("rank_total_cost", "")
        check(got_rank in (str(i), f"{i}.0"), f"plan {pid}: rank_total_cost == {i}",
              f"got {got_rank!r}")
    for pid, v in expected.items():
        if not v[1]:
            check(comp.get(pid, {}).get("rank_total_cost", "") == "",
                  f"plan {pid}: failing plan has no rank")

    # schedules spot-check via closed-form balance (optional; requires file)
    if args.schedules and os.path.exists(args.schedules):
        sch = read_csv(args.schedules)
        for p in plans:
            pid = p["plan_id"]
            P = D(str(p["principal"])); rate = D(str(p["annual_rate_pct"])); n = int(p["term_months"])
            rows = [r for r in sch if r["plan_id"] == pid]
            check(len(rows) == n, f"schedule {pid}: {n} rows", str(len(rows)))
            if len(rows) != n:
                continue
            check(abs(D(str(rows[-1]["closing_balance"]))) <= D("0.02"),
                  f"schedule {pid}: ending balance ~ 0", rows[-1]["closing_balance"])
            for k in (1, n // 2, n):
                exp_b = balance_after(P, rate, n, k)
                check(abs(D(str(rows[k-1]["closing_balance"])) - exp_b) <= D("0.02"),
                      f"schedule {pid}: closing balance after payment {k}",
                      f"{rows[k-1]['closing_balance']} vs {exp_b:.4f}")

    # write per-plan detail file
    if args.out:
        lines = []
        for p in plans:
            pid = p["plan_id"]
            P = D(str(p["principal"])); rate = D(str(p["annual_rate_pct"])); n = int(p["term_months"])
            uf = P * D(str(p["upfront_fee_pct"])) / D(100)
            mf = D(str(p["monthly_fee"]))
            pmt = level_payment(P, rate, n)
            interest = pmt * n - P
            fees = uf + mf * n
            cost = interest + fees
            outflow = pmt + mf
            net = P - uf
            apr = D(12) * irr_monthly(net, outflow, n) * D(100)
            lines.append([pid, f"{pmt:.4f}", f"{outflow:.4f}", f"{interest:.4f}",
                          f"{fees:.4f}", f"{cost:.4f}", f"{outflow*n:.4f}", f"{net:.4f}",
                          f"{apr:.4f}", "PASS" if outflow <= cap + CAP_EPS else "FAIL"])
        outpath = os.path.join(args.out, "stage2_expected.csv")
        with open(outpath, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["plan_id", "monthly_payment", "monthly_outflow", "total_interest",
                        "total_fees", "total_cost", "total_paid", "net_proceeds",
                        "effective_apr_pct(review)", "affordability(review)"])
            w.writerows(lines)
        print(f"wrote {outpath}")


def main():
    ap = argparse.ArgumentParser(description="Independent Reviewer recompute (decimal + closed-form)")
    ap.add_argument("--cmd", required=True, choices=["plans", "payments"])
    ap.add_argument("--plans"); ap.add_argument("--affordability")
    ap.add_argument("--loans"); ap.add_argument("--batch")
    ap.add_argument("--comparison"); ap.add_argument("--report"); ap.add_argument("--schedules")
    ap.add_argument("--rules"); ap.add_argument("--manifest"); ap.add_argument("--out")
    a = ap.parse_args()

    if a.cmd == "payments":
        review_payments(a)
    else:
        review_plans(a)

    bad = results.count(False)
    print(f"\n{len(results) - bad} passed, {bad} failed")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
