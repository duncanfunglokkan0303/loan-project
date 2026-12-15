#!/usr/bin/env python3
"""check_payments.py - Stage 3: check a payment batch against the loans.

Part of the loan-plan-payment-check-team Swarm Skill. Implements rules 1, 2,
9 and 10 of data_dictionary.md (tolerance 0.01, REVIEW band 0.5-2.0, REJECT
conditions, amount-due rules) using only the Python 3 standard library.

MANIFEST FREEZE (improvement): before any computation, this script verifies
its inputs (loans.csv, payment_batch.csv, rules.json) against the approved
manifest.json and refuses to run if the manifest file's own SHA-256 differs
from --expected-manifest-sha256 or if ANY input file's hash drifts from the
hash recorded in the manifest. The same frozen manifest gates this Stage 3
script and the Stage 2 plan comparison (compare_plans.py).

All input/output paths are configurable via CLI; defaults are resolved
relative to the skill folder (no absolute paths).

Usage:
  python3 scripts/check_payments.py \
      --loans examples/loans.csv --batch examples/payment_batch.csv \
      --rules examples/rules.json \
      --manifest examples/manifest.json --expected-manifest-sha256 <sha256> \
      --out output/payment_report.csv

The program computes the SHA-256 of the manifest file and refuses to run
(clear error, non-zero exit code) when it differs from
--expected-manifest-sha256, or when any input hash drifts from the manifest.
"""

import argparse
import csv
import json
import sys
from decimal import Decimal, ROUND_HALF_UP, getcontext
from pathlib import Path

getcontext().prec = 28

# Resolve defaults relative to the skill root (this file lives in scripts/).
SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import manifest as manifest_mod  # noqa: E402

# Column names for the output report.
REPORT_COLUMNS = [
    "row_no", "payment_id", "loan_id", "installment_no", "amount_paid",
    "amount_due", "difference", "ratio", "status", "reason",
]


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def parse_args(argv=None):
    p = argparse.ArgumentParser(
        description="Check a payment batch against loan schedules (Stage 3).")
    p.add_argument("--loans", default=str(SKILL_ROOT / "examples" / "loans.csv"),
                   help="Path to loans.csv (default: <skill>/examples/loans.csv)")
    p.add_argument("--batch", default=str(SKILL_ROOT / "examples" / "payment_batch.csv"),
                   help="Path to payment_batch.csv (default: <skill>/examples/payment_batch.csv)")
    p.add_argument("--rules", default=str(SKILL_ROOT / "examples" / "rules.json"),
                   help="Path to rules.json (default: <skill>/examples/rules.json)")
    p.add_argument("--manifest", default=str(SKILL_ROOT / "examples" / "manifest.json"),
                   help="Path to frozen manifest.json (default: <skill>/examples/manifest.json)")
    p.add_argument("--expected-manifest-sha256", required=True,
                   help="Approved SHA-256 of the manifest file; run refuses if mismatch")
    p.add_argument("--out", default=str(SKILL_ROOT / "output" / "payment_report.csv"),
                   help="Output payment_report.csv path (default: <skill>/output/payment_report.csv)")
    return p.parse_args(argv)


# --------------------------------------------------------------------------
# Rules-file loading (JSON parse; integrity is enforced by the manifest gate)
# --------------------------------------------------------------------------

def load_rules(path):
    """Return the parsed rules dict, or None when the file is unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as exc:
        sys.stderr.write("ERROR: rules file unreadable: {}\n".format(exc))
        return None


# --------------------------------------------------------------------------
# Loan model (rules 1, 2 and 9)
# --------------------------------------------------------------------------

def level_payment(P, r, n):
    """Rule 2: PMT = P*r/(1-(1+r)^-n); if r == 0, PMT = P/n."""
    if r == 0:
        return P / Decimal(n)
    return P * r / (Decimal(1) - (Decimal(1) + r) ** -n)


def amount_due_for(loan, k):
    """Rule 9: amount due for instalment k of a loan."""
    P = loan["principal"]
    r = loan["monthly_rate"]
    n = loan["term_months"]
    fee = loan["monthly_fee"]
    if loan["repayment_type"] == "amortizing":
        return level_payment(P, r, n) + fee
    # interest_only: interest each month, principal repaid with the last instalment
    if k < n:
        return P * r + fee
    return P * r + fee + P


# --------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------

def read_csv_rows(path):
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))
    except FileNotFoundError:
        sys.stderr.write("ERROR: input file not found: {}\n".format(path))
        sys.exit(1)


def load_loans(rows):
    loans = {}
    for row in rows:
        loan_id = row["loan_id"].strip()
        loans[loan_id] = {
            "loan_id": loan_id,
            "repayment_type": row["repayment_type"].strip(),
            "principal": Decimal(row["principal"]),
            "annual_rate_pct": Decimal(row["annual_rate_pct"]),
            "monthly_rate": Decimal(row["annual_rate_pct"]) / Decimal(12) / Decimal(100),
            "term_months": int(Decimal(row["term_months"])),
            "monthly_fee": Decimal(row["monthly_fee"]),
        }
    return loans


# --------------------------------------------------------------------------
# Payment classification (rule 10; checked in order, first match wins)
# --------------------------------------------------------------------------

def reject_reason(payment_id, loan_id, installment_no, amount_raw, seen_ids,
                  loans, tolerance=None):
    """Return the first applicable REJECT reason (rule 10 order), or None."""
    if payment_id in seen_ids:
        return "REJECT: duplicate payment_id '{}' (second or later occurrence)".format(
            payment_id)
    if loan_id not in loans:
        return "REJECT: unknown loan_id '{}'".format(loan_id)
    loan = loans[loan_id]
    if installment_no < 1 or installment_no > loan["term_months"]:
        return "REJECT: installment_no {} outside 1..{} for loan {}".format(
            installment_no, loan["term_months"], loan_id)
    if amount_raw is None or amount_raw.strip() == "":
        return "REJECT: amount_paid is blank"
    try:
        paid = Decimal(amount_raw)
    except Exception:
        return "REJECT: amount_paid '{}' is non-numeric".format(amount_raw.strip())
    if paid <= 0:
        return "REJECT: amount_paid {} is zero or negative".format(paid)
    return None


def classify(payment_id, loan_id, installment_no, amount_raw, seen_ids, loans):
    """Return (status, reason, amount_due|None). amount_due is None for REJECT."""
    reason = reject_reason(payment_id, loan_id, installment_no, amount_raw,
                           seen_ids, loans)
    if reason is not None:
        return "REJECT", reason, None

    paid = Decimal(amount_raw)
    due = amount_due_for(loans[loan_id], installment_no)
    diff = paid - due
    ratio = paid / due if due != 0 else Decimal("Infinity")

    if abs(diff) <= Decimal("0.01"):
        return ("MATCH",
                "MATCH: |amount_paid - amount_due| = {} <= tolerance 0.01".format(
                    diff.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
                due)
    if Decimal("0.5") <= ratio <= Decimal("2.0"):
        return ("REVIEW",
                "REVIEW: not a match; ratio paid/due = {} within 0.5..2.0".format(
                    ratio.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                due)
    return ("FLAG",
            "FLAG: ratio paid/due = {} outside 0.5..2.0".format(
                ratio.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            due)


# --------------------------------------------------------------------------
# Output (full precision kept internally; round only when writing)
# --------------------------------------------------------------------------

def fmt4(v):
    return v.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def fmt2(v):
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def main(argv=None):
    args = parse_args(argv)

    # MANIFEST FREEZE pre-flight: refuse to run on any input drift.
    manifest_errors = manifest_mod.verify_manifest(
        args.manifest, args.expected_manifest_sha256,
        {"loans": args.loans, "batch": args.batch, "rules": args.rules})
    if manifest_errors:
        sys.stderr.write("MANIFEST FREEZE check FAILED:\n")
        for e in manifest_errors:
            sys.stderr.write("  - {}\n".format(e))
        return 1
    sys.stdout.write("Manifest freeze check passed: loans.csv, payment_batch.csv "
                     "and rules.json match the approved manifest ({}).\n".format(
                         args.expected_manifest_sha256))

    rules = load_rules(args.rules)
    if rules is None:
        return 1

    batch_rows = read_csv_rows(args.batch)
    loans = load_loans(read_csv_rows(args.loans))

    seen_ids = set()
    out_rows = []
    for idx, row in enumerate(batch_rows, start=1):
        payment_id = row["payment_id"].strip()
        loan_id = row["loan_id"].strip()
        inst_raw = row["installment_no"].strip()
        amount_raw = row["amount_paid"] if "amount_paid" in row else None

        try:
            installment_no = int(Decimal(inst_raw))
        except Exception:
            installment_no = -1  # non-numeric -> out of range path is not reached;
                                 # invalid_amount/unknown handling below

        status, reason, due = classify(payment_id, loan_id, installment_no,
                                       amount_raw, seen_ids, loans)
        seen_ids.add(payment_id)

        if due is None:
            out_rows.append({
                "row_no": idx, "payment_id": payment_id, "loan_id": loan_id,
                "installment_no": inst_raw,
                "amount_paid": amount_raw.strip() if amount_raw else "",
                "amount_due": "", "difference": "", "ratio": "",
                "status": status, "reason": reason,
            })
        else:
            paid = Decimal(amount_raw)
            diff = paid - due
            ratio = paid / due if due != 0 else Decimal("Infinity")
            out_rows.append({
                "row_no": idx, "payment_id": payment_id, "loan_id": loan_id,
                "installment_no": inst_raw,
                "amount_paid": amount_raw.strip(),
                "amount_due": str(fmt4(due)),
                "difference": str(fmt4(diff)),
                "ratio": str(fmt2(ratio)),
                "status": status, "reason": reason,
            })

    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=REPORT_COLUMNS)
        writer.writeheader()
        for r in out_rows:
            writer.writerow(r)

    counts = {}
    for r in out_rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    sys.stdout.write("Wrote {} rows to {}\n".format(len(out_rows), args.out))
    sys.stdout.write("Counts: {}\n".format(
        ", ".join("{}={}".format(k, v) for k, v in sorted(counts.items()))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
