# Plan: Phase 10

**Status:** Approved in advance by the owner on 31 December 2026, not yet reviewed

## Concepts

- **Verification and validation.** Verification asks if the calculation was done right. Validation asks if it was the right calculation. Code is good at the first and can only give hints for the second.
- **Seeded errors.** To know how well a smoke detector works, you need smoke. We damage correct programs on purpose and count how many we notice.
- **False alarms.** A check that flags everything finds every error. So each detection rate stands next to the share of correct programs that are flagged.
- **Two calculations.** The engine uses decimals with units. The second one uses exact fractions, writes every number out in full, and shares no arithmetic with the engine. The same bug in both is unlikely.

## Design

| File | Content |
| --- | --- |
| `verification/checks.py` | `Check(name, passed, detail)`, `check_sources`, `check_recalculation`, `check_question`, and `verify`, which runs all of them |
| `workflow/answer.py` | Converts to the asked unit, runs the checks, and raises `CalculationError` for a failed hard check, so the graph plans again without new edges. `Answer.checks` |
| `api/verify.py` | `POST /verify` with a program, and optionally a question and a claimed number |
| `evaluation/seeded_errors.py` | Builds the damaged programs and the report `docs/verification-report.md`, run by `scripts/dataset.py` |
| `scripts/evaluate.py` | Version `v3`, the warnings by category, and the system `missing`: the graph on a page without its labelled evidence |

**Question checks**

| Name | Fails when |
| --- | --- |
| `years` | A cited cell has a year far from the question's, the question says "from 2019 to 2023" and one of the two is not cited, or the cited rows have a year that the question names and the program does not use. Questions about a time after or before a date are left out |
| `direction` | A change is calculated as earlier minus later, or divided by the later value |
| `share` | "What percentage of" gives less than 0% or more than 100% |
| `result_kind` | The question asks for a percentage and the result is not one |

Rules are written with train programs and with our stored answers for dev in view, so new questions may show slightly lower rates. The test split stays unseen.

## Risks

| Risk | Answer |
| --- | --- |
| The second calculation copies an error of the first | It reads the program and the citations only, and is tested on all gold programs, which the benchmark executor already confirmed |
| Warnings that are often wrong get ignored | Their precision is in the report, and each names the year or value it means |
| Labels reach the model in `missing` | They only decide which lines are taken away. The model sees less, and a test checks it |

## Cost

The first plans come from the cache. `missing` needs 100 new calls, about $0.015.
