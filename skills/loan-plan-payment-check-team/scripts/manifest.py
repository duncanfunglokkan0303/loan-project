#!/usr/bin/env python3
"""manifest.py — MANIFEST FREEZE helper for the loan-plan-payment-check-team skill.

Python 3 standard library only.

The manifest-freeze improvement: ONE manifest (JSON) records the SHA-256 of every
input the workflow consumes — plans.csv, affordability.csv, loans.csv,
payment_batch.csv and rules.json. compare_plans.py and check_payments.py both
refuse to run if ANY of their input files' hashes drift from the approved
manifest (or if the manifest file itself does not match the approved hash).

Subcommands:
  build   -- compute SHA-256 of every input and write <out> manifest.json
  verify  -- check the on-disk inputs against an existing manifest (exit 0/1)

Usage:
  python3 scripts/manifest.py build \
      --plans <plans.csv> --affordability <affordability.csv> \
      --loans <loans.csv> --batch <payment_batch.csv> --rules <rules.json> \
      --out <manifest.json>
  python3 scripts/manifest.py verify \
      --manifest <manifest.json> --expected-manifest-sha256 <sha256> \
      --plans <plans.csv> --affordability <affordability.csv> \
      --loans <loans.csv> --batch <payment_batch.csv> --rules <rules.json>
"""

import argparse
import hashlib
import json
import os
import sys

INPUT_FIELDS = ["plans", "affordability", "loans", "batch", "rules"]


def sha256_hex(path):
    """SHA-256 of a file's bytes (hex)."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(inputs, out_path):
    """Write a manifest.json recording the SHA-256 of each input.

    inputs: dict of logical-name -> file path, e.g. {"plans": "...", ...}.
    Returns the manifest dict.
    """
    entries = {}
    for name in INPUT_FIELDS:
        path = inputs[name]
        if not os.path.exists(path):
            raise FileNotFoundError(
                "manifest build: input '{}' not found: {}".format(name, path))
        entries[name] = sha256_hex(path)
    manifest = {
        "schema_version": "1.0",
        "description": "Frozen input manifest for the loan plan / payment check "
                       "workflow (manifest freeze over ALL inputs).",
        "files": entries,
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)
        fh.write("\n")
    return manifest


def verify_manifest(manifest_path, expected_manifest_sha256, inputs):
    """Verify on-disk inputs against a manifest and the manifest itself.

    Returns a list of error strings (empty = all verified). Each error is a
    human-readable one-liner so callers can print them and exit non-zero.
    """
    errors = []

    # 1) the manifest file itself must be the approved version
    if not os.path.exists(manifest_path):
        errors.append("manifest file not found: {}".format(manifest_path))
        return errors
    actual_manifest_sha = sha256_hex(manifest_path)
    if actual_manifest_sha != expected_manifest_sha256:
        errors.append(
            "manifest SHA-256 mismatch: on-disk manifest is {} but approved "
            "manifest SHA-256 is {} — refusing to run".format(
                actual_manifest_sha, expected_manifest_sha256))

    try:
        with open(manifest_path, "r", encoding="utf-8") as fh:
            manifest = json.load(fh)
    except Exception as exc:
        errors.append("manifest file unreadable: {}".format(exc))
        return errors

    recorded = manifest.get("files", {})
    # 2) every input this caller consumes must match the recorded hash
    for name in INPUT_FIELDS:
        if name not in inputs or inputs[name] is None:
            continue
        path = inputs[name]
        if not os.path.exists(path):
            errors.append("input '{}' not found: {}".format(name, path))
            continue
        actual = sha256_hex(path)
        if name not in recorded:
            errors.append(
                "input '{}' has no recorded hash in the manifest — refusing to "
                "run".format(name))
            continue
        if actual != recorded[name]:
            errors.append(
                "input '{}' hash drift: on-disk {} is {} but frozen manifest "
                "records {} — refusing to run".format(
                    name, path, actual, recorded[name]))
    return errors


def _add_input_args(p):
    p.add_argument("--plans", help="plans.csv path")
    p.add_argument("--affordability", help="affordability.csv path")
    p.add_argument("--loans", help="loans.csv path")
    p.add_argument("--batch", help="payment_batch.csv path")
    p.add_argument("--rules", help="rules.json path")


def _collect_inputs(args):
    return {
        "plans": args.plans,
        "affordability": args.affordability,
        "loans": args.loans,
        "batch": args.batch,
        "rules": args.rules,
    }


def main(argv=None):
    p = argparse.ArgumentParser(
        description="Manifest freeze helper (build / verify) for the loan "
                    "plan / payment check workflow.")
    sub = p.add_subparsers(dest="cmd", required=True)

    pb = sub.add_parser("build", help="compute hashes and write manifest.json")
    _add_input_args(pb)
    pb.add_argument("--out", required=True, help="output manifest.json path")

    pv = sub.add_parser("verify", help="verify inputs against a manifest")
    pv.add_argument("--manifest", required=True, help="manifest.json path")
    pv.add_argument("--expected-manifest-sha256", required=True,
                    help="approved SHA-256 of the manifest file itself")
    _add_input_args(pv)

    args = p.parse_args(argv)

    if args.cmd == "build":
        inputs = _collect_inputs(args)
        missing = [n for n in INPUT_FIELDS if not inputs[n]]
        if missing:
            p.error("build requires all inputs; missing: {}".format(
                ", ".join(missing)))
        manifest = build_manifest(inputs, args.out)
        print("Wrote {} (files: {})".format(
            args.out, ", ".join(sorted(manifest["files"]))))
        print("Manifest SHA-256: {}".format(sha256_hex(args.out)))
        return 0

    # verify
    inputs = _collect_inputs(args)
    provided = {n: v for n, v in inputs.items() if v}
    if not provided:
        p.error("verify requires at least one input path")
    errors = verify_manifest(args.manifest, args.expected_manifest_sha256,
                             provided)
    if errors:
        for e in errors:
            sys.stderr.write("ERROR: {}\n".format(e))
        return 1
    print("Manifest verified: inputs match the approved manifest "
          "(manifest SHA-256 {}).".format(args.expected_manifest_sha256))
    return 0


if __name__ == "__main__":
    sys.exit(main())
