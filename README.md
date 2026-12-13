# Loan Project Data Pack (synthetic)

Companion files for the *Loan Plans and Payment Check* practice guide (A5 project).

```text
data/loan/            case 1 inputs: plans, affordability, loans, payment batch, data dictionary
data/loan_case2/      case 2 inputs for the fresh-run test (use only in Stage 4)
reference/            answer key and independent checker (keep outside the project until the Agent has finished)
  reference_calc.py   float/iterative reference calculation  -> expected outputs
  check_outputs.py    independent Decimal/closed-form checker for YOUR outputs (you run it, not the Agent)
  expected/           case 1 reference outputs
  expected_case2/     case 2 reference outputs
```

Copy `data/loan/` and `data/loan_case2/` into the `data/` folder of your fork. Move `reference/` to a
separate folder such as `~/loan-reference`. All data is synthetic; see `data/loan/data_dictionary.md`.
Everything uses Python 3 and the standard library only.

Regenerate the answer key:
`python3 reference/reference_calc.py` and
`python3 reference/reference_calc.py --data-dir data/loan_case2 --out-dir reference/expected_case2`

Licence: Apache-2.0 (same as the course demo repository).
