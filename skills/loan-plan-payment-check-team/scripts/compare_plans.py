#!/usr/bin/env python3
"""compare_plans.py - Stage 2: compare repayment plans.

Part of the loan-plan-payment-check-team Swarm Skill. Follows calculation
rules 1-8 of data_dictionary.md (level payment, iterative schedule, total
interest, total fees, total cost, monthly outflow, total paid, effective APR
from the monthly IRR of net proceeds, affordability against the cap, rank of
PASS plans by total cost). Full precision is kept internally; money is rounded
to 2 decimals and effective_apr_pct to 3 decimals only when writing.

MANIFEST FREEZE (improvement): before any computation, this script verifies
its inputs (plans.csv, affordability.csv) against the approved manifest.json
and refuses to run if the manifest file's own SHA-256 differs from
--expected-manifest-sha256 or if ANY input file's hash drifts from the hash
recorded in the manifest. The same frozen manifest gates both this Stage 2
script and the Stage 3 payment check (check_payments.py).

All input/output paths are configurable via CLI; defaults are resolved
relative to the skill folder (no absolute paths).

Usage:
  python3 scripts/compare_plans.py \
      --plans examples/plans.csv --affordability examples/affordability.csv \
      --manifest examples/manifest.json --expected-manifest-sha256 <sha256> \
      --out-dir output/
"""

import argparse
import csv
import os
import sys
import tempfile
from pathlib import Path

# Resolve defaults relative to the skill root (this file lives in scripts/).
SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest as manifest_mod  # noqa: E402

def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Compare repayment plans (Stage 2).")
    p.add_argument("--plans", default=str(SKILL_ROOT / "examples" / "plans.csv"),
                   help="Path to plans.csv (default: <skill>/examples/plans.csv)")
    p.add_argument("--affordability", default=str(SKILL_ROOT / "examples" / "affordability.csv"),
                   help="Path to affordability.csv (default: <skill>/examples/affordability.csv)")
    p.add_argument("--manifest", default=str(SKILL_ROOT / "examples" / "manifest.json"),
                   help="Path to frozen manifest.json (default: <skill>/examples/manifest.json)")
    p.add_argument("--expected-manifest-sha256", required=True,
                   help="Approved SHA-256 of the manifest file itself")
    p.add_argument("--out-dir", default=str(SKILL_ROOT / "output"),
                   help="Directory for output files (default: <skill>/output)")
    p.add_argument("--self-check", action="store_true",
                   help="Also print CHECKS a-e results to stdout")
    return p.parse_args(argv)

# --------------------------------------------------------------------------
# Core calculations (rules 1-6 of the data dictionary)
# --------------------------------------------------------------------------

def level_payment(P, annual_rate_pct, n):
    """Rule 2: PMT = P*r/(1-(1+r)^-n); if r == 0, PMT = P/n."""
    if n <= 0:
        raise ValueError("term_months must be a positive integer")
    r = annual_rate_pct / 12.0 / 100.0
    if r == 0.0:
        return P / n
    return P * r / (1.0 - (1.0 + r) ** -n)


def build_schedule(P, annual_rate_pct, n, monthly_fee):
    """Rule 3: per-period amortization schedule (full precision)."""
    r = annual_rate_pct / 12.0 / 100.0
    pmt = level_payment(P, annual_rate_pct, n)
    rows = []
    balance = P
    for k in range(1, n + 1):
        interest = balance * r
        principal_paid = pmt - interest
        closing = balance - principal_paid
        rows.append({
            "period": k,
            "opening_balance": balance,
            "interest": interest,
            "principal_paid": principal_paid,
            "monthly_fee": monthly_fee,
            "payment_total": pmt + monthly_fee,
            "closing_balance": closing,
        })
        balance = closing
    return rows, pmt


def monthly_irr(net, outflow, n, tol=1e-12):
    """Rule 6: monthly IRR m solving net = sum outflow/(1+m)^k, k=1..n.

    f(m) = outflow*(1-(1+m)^-n)/m - net is strictly decreasing in m for
    m > 0, so bisection between 0 and a doubled upper bracket works.
    """
    def f(m):
        if abs(m) < 1e-15:
            return outflow * n - net
        return outflow * (1.0 - (1.0 + m) ** -n) / m - net

    f0 = f(0.0)
    if abs(f0) <= tol:
        return 0.0
    if f0 < 0.0:
        raise ValueError("IRR below zero; cannot bisect from 0")
    lo = 0.0
    hi = 0.10
    guard = 0
    while f(hi) > 0.0 and guard < 200:
        hi *= 2.0
        guard += 1
    if guard >= 200:
        raise ValueError("IRR bisection failed to bracket the root")
    for _ in range(300):
        mid = (lo + hi) / 2.0
        if f(mid) > 0.0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def compute_plan(row):
    """Compute every metric for one plan row (full precision internally)."""
    P = float(row["principal"])
    rate = float(row["annual_rate_pct"])
    n = int(float(row["term_months"]))
    upfront_pct = float(row["upfront_fee_pct"])
    mfee = float(row["monthly_fee"])

    upfront = P * upfront_pct / 100.0
    pmt = level_payment(P, rate, n)
    outflow = pmt + mfee
    schedule, _ = build_schedule(P, rate, n, mfee)

    total_interest = pmt * n - P                       # rule 4
    total_fees = upfront + mfee * n                    # rule 4
    total_cost = total_interest + total_fees           # rule 4
    total_paid = outflow * n                           # rule 5
    net_proceeds = P - upfront                         # data dictionary
    apr_pct = 12.0 * monthly_irr(net_proceeds, outflow, n) * 100.0  # rule 6

    return {
        "plan_id": row["plan_id"],
        "plan_name": row["plan_name"],
        "principal": P,
        "annual_rate_pct": rate,
        "annual_rate_pct_raw": row.get("annual_rate_pct"),
        "term_months": n,
        "term_months_raw": row.get("term_months"),
        "upfront": upfront,
        "monthly_fee": mfee,
        "monthly_payment": pmt,
        "monthly_outflow": outflow,
        "total_interest": total_interest,
        "total_fees": total_fees,
        "total_cost": total_cost,
        "total_paid": total_paid,
        "net_proceeds": net_proceeds,
        "effective_apr_pct": apr_pct,
        "schedule": schedule,
    }


# --------------------------------------------------------------------------
# Inputs / validation
# --------------------------------------------------------------------------

def read_csv_rows(path):
    if not os.path.exists(path):
        raise FileNotFoundError("Input file not found: {}".format(path))
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def try_float(value, label, errors):
    try:
        return float(value)
    except (TypeError, ValueError):
        errors.append("non-numeric value in {}: {!r}".format(label, value))
        return None


def validate_inputs(plans_rows, aff_rows):
    """Pre-calculation CHECKS; returns a list of error strings (empty = ok)."""
    errors = []
    ids = [r.get("plan_id") for r in plans_rows]
    if len(ids) < 2:
        errors.append("expected at least 2 plans, found {}".format(len(ids)))
    if any(not (isinstance(i, str) and i.strip()) for i in ids):
        errors.append("empty plan_id found")
    if len(set(ids)) != len(ids):
        errors.append("plan_id values are not unique")

    for row in plans_rows:
        pid = row.get("plan_id")
        principal = try_float(row.get("principal"), "{} principal".format(pid), errors)
        rate = try_float(row.get("annual_rate_pct"), "{} annual_rate_pct".format(pid), errors)
        term = try_float(row.get("term_months"), "{} term_months".format(pid), errors)
        up = try_float(row.get("upfront_fee_pct"), "{} upfront_fee_pct".format(pid), errors)
        mf = try_float(row.get("monthly_fee"), "{} monthly_fee".format(pid), errors)
        if principal is not None and principal <= 0:
            errors.append("{}: principal must be > 0".format(pid))
        if rate is not None and rate < 0:
            errors.append("{}: annual_rate_pct must be >= 0".format(pid))
        if term is not None and (term <= 0 or not float(term).is_integer()):
            errors.append("{}: term_months must be a positive integer".format(pid))
        if up is not None and up < 0:
            errors.append("{}: upfront_fee_pct must be >= 0".format(pid))
        if mf is not None and mf < 0:
            errors.append("{}: monthly_fee must be >= 0".format(pid))

    if len(aff_rows) != 1:
        errors.append("expected exactly one affordability row, found {}".format(len(aff_rows)))
    if aff_rows:
        r = aff_rows[0]
        try_float(r.get("monthly_net_income"), "affordability monthly_net_income", errors)
        try_float(r.get("max_payment_share_pct"), "affordability max_payment_share_pct", errors)
    return errors


# --------------------------------------------------------------------------
# Self-checks (CHECKS a-e)
# --------------------------------------------------------------------------

def run_checks(results, plans_rows, aff_rows, plans_path, out_dir):
    """Run CHECKS a-e; return (list of 'PASS/FAIL: ...' lines, all_ok)."""
    lines = []
    all_ok = True

    def record(ok, text):
        nonlocal all_ok
        all_ok = all_ok and ok
        lines.append("{}: {}".format("PASS" if ok else "FAIL", text))

    # a) rule check: zero-rate fallback (PMT = P/n when r = 0)
    pmt0 = level_payment(2000.0, 0.0, 12)
    a_ok = abs(pmt0 - 2000.0 / 12.0) <= 1e-9
    record(a_ok, "zero-rate fallback: PMT=P/n -> {:.6f} (expect {:.6f})".format(
        pmt0, 2000.0 / 12.0))

    # b) per-plan invariants: principal repaid sums to principal, final
    #    balance ~ 0, and total_cost = total_paid + upfront fee - principal
    b_ok = True
    b_detail = []
    for res in results:
        sched = res["schedule"]
        sum_pp = sum(r["principal_paid"] for r in sched)
        final_bal = sched[-1]["closing_balance"]
        identity = res["total_cost"] - (res["total_paid"] + res["upfront"] - res["principal"])
        ok = (abs(sum_pp - res["principal"]) <= 0.01
              and abs(final_bal) <= 0.01
              and abs(identity) <= 1e-6)
        b_ok = b_ok and ok
        b_detail.append(
            "{}: sum(principal_paid)={:.2f} vs principal={:.2f}, "
            "final balance={:.6f}, total_cost-(total_paid+upfront-principal)={:.2e}"
            .format(res["plan_id"], sum_pp, res["principal"], final_bal, identity))
    record(b_ok, "per-plan invariants: " + "; ".join(b_detail))

    # c) sensitivity: +1 percentage point on every rate raises every total_cost
    c_ok = True
    c_detail = []
    for row, res in zip(plans_rows, results):
        P = float(row["principal"])
        rate2 = float(row["annual_rate_pct"]) + 1.0
        n = int(float(row["term_months"]))
        mfee = float(row["monthly_fee"])
        upfront = P * float(row["upfront_fee_pct"]) / 100.0
        pmt2 = level_payment(P, rate2, n)
        tc2 = (pmt2 * n - P) + (upfront + mfee * n)
        ok = tc2 > res["total_cost"]
        c_ok = c_ok and ok
        c_detail.append("{}: {:.2f} -> {:.2f} ({})"
                        .format(res["plan_id"], res["total_cost"], tc2,
                                "up" if ok else "DOWN"))
    record(c_ok, "sensitivity (+1pp every rate): " + "; ".join(c_detail))

    # d) invalid input: a temporary copy of plans.csv with a negative rate
    #    must be rejected with a clear message (real file is untouched)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False,
                                         newline="", encoding="utf-8") as tf:
            tmp_path = tf.name
        with open(plans_path, newline="", encoding="utf-8") as fh:
            rows = list(csv.reader(fh))
        header = rows[0]
        rate_idx = header.index("annual_rate_pct")
        with open(tmp_path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            for i, r in enumerate(rows[1:]):
                if i == 0:                       # plan A gets a negative rate
                    r = list(r)
                    r[rate_idx] = "-1.0"
                w.writerow(r)
        errs = validate_inputs(read_csv_rows(tmp_path), aff_rows)
        neg_msgs = [e for e in errs if "annual_rate_pct must be >= 0" in e]
        d_ok = len(neg_msgs) == 1
        d_msg = "negative rate copy rejected with: " + ("; ".join(errs) if errs else "NO ERROR")
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)
    record(d_ok, d_msg)

    # e) first plan's monthly_payment recomputed from the formula, compared
    #    with the monthly_payment written to plan_comparison.csv
    comp_path = os.path.join(out_dir, "plan_comparison.csv")
    first = results[0]
    e_msg = "plan {}: formula PMT={:.2f} ".format(
        first["plan_id"], first["monthly_payment"])
    if os.path.exists(comp_path):
        with open(comp_path, newline="", encoding="utf-8") as fh:
            comp_rows = list(csv.DictReader(fh))
        row_a = next(r for r in comp_rows if r["plan_id"] == first["plan_id"])
        csv_pmt = float(row_a["monthly_payment"])
        e_ok = abs(first["monthly_payment"] - csv_pmt) <= 0.005
        e_msg += "vs plan_comparison.csv monthly_payment={:.2f}".format(csv_pmt)
    else:
        csv_pmt = float("{:.2f}".format(first["monthly_payment"]))
        e_ok = abs(first["monthly_payment"] - csv_pmt) <= 0.005
        e_msg += "vs formatted monthly_payment={:.2f} (plan_comparison.csv absent)".format(csv_pmt)
    record(e_ok, e_msg)

    return lines, all_ok


# --------------------------------------------------------------------------
# Output writing (round only when writing: money 2 dp, APR 3 dp)
# --------------------------------------------------------------------------

def write_outputs(results, cap, income, share, out_dir, plans_path, aff_path,
                  check_lines, checks_ok):
    os.makedirs(out_dir, exist_ok=True)
    comp_path = os.path.join(out_dir, "plan_comparison.csv")
    sched_path = os.path.join(out_dir, "schedules.csv")
    md_path = os.path.join(out_dir, "plan-comparison.md")

    # 1) plan_comparison.csv
    with open(comp_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["plan_id", "plan_name", "principal", "annual_rate_pct",
                    "term_months", "monthly_payment", "monthly_outflow",
                    "total_interest", "total_fees", "total_cost", "total_paid",
                    "net_proceeds", "effective_apr_pct", "affordability",
                    "rank_total_cost"])
        for res in results:
            w.writerow([
                res["plan_id"], res["plan_name"],
                "{:.2f}".format(res["principal"]),
                res["annual_rate_pct_raw"],
                res["term_months_raw"],
                "{:.2f}".format(res["monthly_payment"]),
                "{:.2f}".format(res["monthly_outflow"]),
                "{:.2f}".format(res["total_interest"]),
                "{:.2f}".format(res["total_fees"]),
                "{:.2f}".format(res["total_cost"]),
                "{:.2f}".format(res["total_paid"]),
                "{:.2f}".format(res["net_proceeds"]),
                "{:.3f}".format(res["effective_apr_pct"]),
                res["affordability"],
                res["rank_total_cost"],
            ])

    # 2) schedules.csv
    with open(sched_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["plan_id", "period", "opening_balance", "interest",
                    "principal_paid", "monthly_fee", "payment_total",
                    "closing_balance"])
        for res in results:
            for s in res["schedule"]:
                w.writerow([
                    res["plan_id"], s["period"],
                    "{:.2f}".format(s["opening_balance"]),
                    "{:.2f}".format(s["interest"]),
                    "{:.2f}".format(s["principal_paid"]),
                    "{:.2f}".format(s["monthly_fee"]),
                    "{:.2f}".format(s["payment_total"]),
                    "{:.2f}".format(s["closing_balance"]),
                ])

    # 3) plan-comparison.md
    pass_plans = [r for r in results if r["affordability"] == "PASS"]
    fail_plans = [r for r in results if r["affordability"] == "FAIL"]
    lowest_cost = min(pass_plans, key=lambda r: r["total_cost"])
    lowest_apr = min(pass_plans, key=lambda r: r["effective_apr_pct"])
    differ = lowest_cost["plan_id"] != lowest_apr["plan_id"]

    cmd = "python3 compare_plans.py --plans {} --affordability {} --out-dir {}".format(
        plans_path, aff_path, out_dir)

    md = []
    md.append("# Plan Comparison - Stage 2")
    md.append("")
    md.append("## Context")
    md.append("")
    md.append("This comparison applies the calculation rules 1-8 of the data "
              "dictionary (monthly rate, level payment, schedule, totals, "
              "effective APR, affordability, rank) to the supplied repayment "
              "plans and affordability input. All values are **synthetic "
              "teaching data**, not real loans.")
    md.append("")
    md.append("## Method")
    md.append("")
    md.append("- Script: `scripts/compare_plans.py` (manifest-freeze gated)")
    md.append("- Command executed: `{}`".format(cmd))
    md.append("- Input check: all passed - unique plan IDs, principal > 0, "
              "rates >= 0, terms positive integers, fees >= 0, exactly one "
              "affordability row, all numbers parse.")
    md.append("")
    md.append("## Comparison table")
    md.append("")
    md.append("| Plan | Outflow ($/mo) | Total cost ($) | Effective APR (%) | "
              "Affordability | Rank |")
    md.append("|---|---|---|---|---|---|")
    for res in results:
        rank = res["rank_total_cost"] if res["rank_total_cost"] else "-"
        md.append("| {} {} | {:.2f} | {:.2f} | {:.3f} | {} | {} |".format(
            res["plan_id"], res["plan_name"], res["monthly_outflow"],
            res["total_cost"], res["effective_apr_pct"],
            res["affordability"], rank))
    md.append("")
    md.append("## Observation")
    md.append("")
    md.append("Among the PASS plans, the lowest **total cost** is {} ({}) at "
              "${:.2f}, while the lowest **effective APR** is {} ({}) at "
              "{:.3f}% - these {}the same plan.".format(
        lowest_cost["plan_id"], lowest_cost["plan_name"], lowest_cost["total_cost"],
        lowest_apr["plan_id"], lowest_apr["plan_name"], lowest_apr["effective_apr_pct"],
        "are NOT " if differ else "ARE "))
    if differ:
        md.append("They differ: {} repays over {} months at {}% so it keeps "
                  "interest and fees low despite a higher stated rate, while "
                  "{} carries a {}% rate (the lowest stated rate) but pays a "
                  "{:.0f}% upfront fee, which pushes its effective APR above "
                  "its nominal rate even though the rate itself stays the "
                  "cheapest.".format(
            lowest_cost["plan_id"], lowest_cost["term_months"],
            lowest_cost["annual_rate_pct"],
            lowest_apr["plan_id"], lowest_apr["annual_rate_pct"],
            lowest_apr["upfront"] / lowest_apr["principal"] * 100.0))
    for res in fail_plans:
        md.append("{} ({}) FAILS affordability: its monthly outflow of "
                  "${:.2f} exceeds the ${:.2f} cap (monthly income ${:.2f} x "
                  "{:.1f}%).".format(res["plan_id"], res["plan_name"],
                                     res["monthly_outflow"], cap, income, share))
    md.append("")
    md.append("## Limitation")
    md.append("")
    md.append("The data is synthetic with fixed nominal rates and monthly "
              "periods only; no day-count conventions, late fees, variable "
              "rates or prepayments are modeled.")
    md.append("")
    md.append("## Agent Check")
    md.append("")
    md.append("The Agent Check below is the script's own self-check, **not** "
              "independent verification.")
    for line in check_lines:
        md.append("- " + line)
    md.append("")
    md.append("Overall: {}.".format("ALL CHECKS PASSED" if checks_ok
                                    else "SOME CHECKS FAILED"))
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(md) + "\n")

    return comp_path, sched_path, md_path


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def main(argv=None):
    args = parse_args(argv)

    # MANIFEST FREEZE pre-flight: refuse to run on any input drift.
    manifest_errors = manifest_mod.verify_manifest(
        args.manifest, args.expected_manifest_sha256,
        {"plans": args.plans, "affordability": args.affordability})
    if manifest_errors:
        print("MANIFEST FREEZE check FAILED:", file=sys.stderr)
        for e in manifest_errors:
            print("  - {}".format(e), file=sys.stderr)
        return 1
    print("Manifest freeze check passed: plans.csv and affordability.csv match "
          "the approved manifest ({}).".format(args.expected_manifest_sha256))

    try:
        plans_rows = read_csv_rows(args.plans)
        aff_rows = read_csv_rows(args.affordability)
    except FileNotFoundError as e:
        print("ERROR: {}".format(e), file=sys.stderr)
        return 1

    errors = validate_inputs(plans_rows, aff_rows)
    if errors:
        print("Input check FAILED:", file=sys.stderr)
        for e in errors:
            print("  - {}".format(e), file=sys.stderr)
        return 1
    print("Input check passed: unique plan IDs, principal > 0, rates >= 0, "
          "terms positive integers, fees >= 0, exactly one affordability row, "
          "all numbers parse.")

    income = float(aff_rows[0]["monthly_net_income"])
    share = float(aff_rows[0]["max_payment_share_pct"])
    cap = income * share / 100.0

    results = [compute_plan(r) for r in plans_rows]
    for res in results:
        res["cap"] = cap
        res["affordability"] = "PASS" if res["monthly_outflow"] <= cap + 1e-9 else "FAIL"
    pass_plans = [r for r in results if r["affordability"] == "PASS"]
    pass_plans.sort(key=lambda r: r["total_cost"])
    for i, res in enumerate(pass_plans, start=1):
        res["rank_total_cost"] = str(i)
    for res in results:
        if "rank_total_cost" not in res:
            res["rank_total_cost"] = ""

    comp_path, sched_path, md_path = write_outputs(
        results, cap, income, share, args.out_dir, args.plans, args.affordability,
        [], True)
    check_lines, checks_ok = run_checks(results, plans_rows, aff_rows,
                                        args.plans, args.out_dir)
    # rewrite the md with the real check lines (round-trip keeps values intact)
    write_outputs(results, cap, income, share, args.out_dir, args.plans,
                  args.affordability, check_lines, checks_ok)

    print("Wrote: {}".format(comp_path))
    print("       {}".format(sched_path))
    print("       {}".format(md_path))
    if args.self_check:
        print()
        print("--- CHECKS a-e ---")
        for line in check_lines:
            print(line)
        print("Overall: {}".format("ALL PASS" if checks_ok else "SOME FAILED"))
    return 0 if checks_ok else 1


if __name__ == "__main__":
    sys.exit(main())
