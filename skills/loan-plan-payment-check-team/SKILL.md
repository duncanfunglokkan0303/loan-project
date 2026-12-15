---
name: loan-plan-payment-check-team
description: |
  Specialization pipeline (Leader + Payment Worker + Independent Reviewer) that compares repayment plans and checks a payment batch against frozen, hash-bound inputs with three human approval gates and independent recompute.
  Use when you need to compare repayment plans or verify a payment batch against loan schedules with a frozen manifest, reproducible evidence and a separate reviewer.
  Do NOT use for live lending advice, unfrozen or ad-hoc calculations, or runs that skip human approval gates.
version: "0.1"
kind: swarm-skill
data:
  - plans.csv
  - affordability.csv
  - loans.csv
  - payment_batch.csv
  - rules.json
roles:
  - id: team-leader
    kind: ai_agent
    purpose: "Pipeline orchestrator: enforces the three human gates, binds approvals to the frozen manifest SHA-256, records human decisions verbatim."
    skills: []
    tools: [python3]
  - id: payment-worker
    kind: ai_agent
    purpose: "Implementer: builds the frozen manifest (ALL input hashes), runs both checkers against the approved hash, refuses on any drift."
    skills: []
    tools: [python3, scripts/manifest.py, scripts/compare_plans.py, scripts/check_payments.py]
  - id: payment-reviewer
    kind: ai_agent
    purpose: "Independent verifier: recomputes every metric with decimal + closed-form math, never reads Worker code, reports disagreements verbatim."
    skills: []
    tools: [python3, checks/check_outputs.py]
---

# Loan Plan Payment Check Team

A 3-role **C-pattern** specialization pipeline (Leader + Payment Worker + Independent Reviewer) that runs a two-stage loan workflow — Stage 2 plan comparison (`compare_plans.py`, rules 1-8) and Stage 3 payment check (`check_payments.py`, rules 9-10) — with hard sequential handoffs, three human approval gates (plan approval, manifest freeze, final acceptance), and an Independent Reviewer that re-derives every number from scratch with a different method. It solves the single-agent failure mode where one agent computes, freezes and verifies its own work, letting stage boundaries blur and self-review converge.

**Improvement (manifest freeze over ALL inputs):** ONE frozen manifest records the SHA-256 of plans + affordability + loans + payment batch + rules. Both scripts refuse to run if the manifest file's own SHA-256 differs from the approved value or if ANY input hash drifts — the freeze gates every computation, not just the rules.

## Workflow

0. **Pre-flight: check dependencies** — read [dependencies.yaml](dependencies.yaml) and verify `python3` (stdlib only, offline), `scripts/manifest.py` (build/verify), `scripts/compare_plans.py`, `scripts/check_payments.py`, `checks/check_outputs.py`, and the configured input CSVs + rules.json (columns per the `data` section). Report missing items: `required: true` = likely fails without it; **the human decides** go/no-go.

1. **Plan approval gate (gate 1)** — Leader presents the plan (gate order, owners, dependencies, boundaries, the manifest-freeze improvement); the human approves explicitly in chat. Recorded verbatim.

2. **Build the frozen manifest** — Payment Worker runs `scripts/manifest.py build` over the five configured inputs → `manifest.json` recording ALL input SHA-256s, with its own SHA-256 printed.

3. **Manifest freeze gate (gate 2)** — Leader presents the manifest path, its SHA-256 and the five input hashes; the human explicitly approves the freeze. The approved hash becomes `APPROVED_MANIFEST_SHA256`, the single fingerprint both scripts enforce.

4. **Stage 2: plan comparison** — Payment Worker runs `compare_plans.py` with `--expected-manifest-sha256 <APPROVED_MANIFEST_SHA256>` → `plan_comparison.csv`, `schedules.csv`, `plan-comparison.md`. Refuses on any hash drift.

5. **Stage 3: payment check** — Payment Worker runs `check_payments.py` with the approved hash → `payment_report.csv` (one row per batch row, none dropped, REJECT rows blank in amount_due/difference/ratio). Also demonstrates the wrong-hash refusal once.

6. **Independent review** — Independent Reviewer recomputes every plan metric and every batch row's amount_due/status from the raw CSVs (decimal arithmetic + closed-form balance/payment, a different method; never reads the Worker's code) and compares row by row; writes review code/results + the Agent check summary.

7. **Final acceptance gate (gate 3)** — Leader presents status counts, the Reviewer's agreement report and the limitations; the human accepts or requests a targeted revision. Recorded verbatim.

8. **Final: emit notes + completion report** — Leader writes `<out>/payment-check-notes.md` (Agent check summary) and appends the human's three decisions verbatim, preserving the Reviewer's section. See the Final Report Format in [workflow.md](workflow.md) Step 8.

## Roles

| id | Purpose | When dispatched | Input | Key dependencies | Role file |
|---|---|---|---|---|---|
| team-leader | Orchestrator: gates, manifest-hash binding, verbatim decisions | Every run (continuous) | Team plan, manifest + freeze proposal, stage outputs, Reviewer summary, human chat decisions | python3 (hash verification) | [roles/team-leader.md](roles/team-leader.md) |
| payment-worker | Implementer: manifest + both stage runs | Steps 2, 4, 5 | five input files, approved manifest hash, output folder | python3, scripts/manifest.py, scripts/compare_plans.py, scripts/check_payments.py | [roles/payment-worker.md](roles/payment-worker.md) |
| payment-reviewer | Independent verification + check summary | Step 6 | raw CSVs, rules.json, worker outputs, review folder | python3, checks/check_outputs.py | [roles/payment-reviewer.md](roles/payment-reviewer.md) |

> Before dispatching each teammate, read the corresponding role file and extract the `## Inline Persona for Teammate` section — paste it directly into the dispatch prompt. Most adopting agents do NOT auto-load role files for teammates.

## Files

| File | What it contains | When to read |
|---|---|---|
| [workflow.md](workflow.md) | Mermaid diagram, step-by-step protocol (executor/input/output/serial-parallel/quality gate per step), the three human gates, manifest-freeze pre-flight, Final Report format | Before first dispatch — the complete playbook |
| [bind.md](bind.md) | Resource limits, behavioral constraints (Leader-does-not-author, Worker-does-not-decide, Reviewer method independence, freeze-then-run), failure handling and degraded modes | When hitting limits, handling failures, or needing degraded-mode rules |
| [roles/*.md](roles/) | Per-role identity, success criteria, boundary, output schema, Inline Persona for Teammate | Before dispatching each teammate — extract Inline Persona |
| [dependencies.yaml](dependencies.yaml) | Required data (input CSV columns), skills and tools to run | **Startup** — verify deps, report missing items, human decides go/no-go |
| [scripts/](scripts/) | manifest.py (build/verify), compare_plans.py (Stage 2), check_payments.py (Stage 3) — stdlib only, configurable paths, manifest-freeze gated | Steps 2, 4, 5 |
| [examples/](examples/) | SMALL SYNTHETIC inputs (plans, affordability, loans, payment batch, rules) + frozen manifest + CHECKS.md (expected counts and known answers as text) | Smoke-testing the packaged skill — NOT real data, NOT answer files |
| [checks/check_outputs.py](checks/check_outputs.py) | Independent checker copied verbatim from the project reference (the Reviewer's method model) | Review step — as a reference for the Reviewer's own from-scratch recompute |
| [IMPROVEMENT.md](IMPROVEMENT.md) | Improvement: manifest freeze over ALL inputs, and its benefit | When reviewing what this skill adds over the original workflow |
