# Phase 3 verification

Checked on 31 December 2026 at commit `b17f553`, on Windows 11, in WSL2, and in [CI](https://github.com/rinshi6/FinSight-AI/actions/runs/52952170244).

| ID | Proof | Observed | Result |
| --- | --- | --- | --- |
| AC-1 | `test_download.py`, and two real downloads in new folders | A changed byte, a missing file, a cut connection and a silent server each fail with the file's name and leave nothing behind. Both real downloads match | Pass |
| AC-2 | `test_split_sizes_and_pages` | 6,251 / 883 / 1,147 / 919 questions and 2,789 pages | Pass |
| AC-3 | `test_nothing_outside_the_allowlist_is_copied`, `test_no_other_field_reaches_pages_or_questions` | Made-up fields are dropped; no other FinQA field name is in the processed pages or questions | Pass |
| AC-4 | `test_operands.py` and the [operand report](../../docs/operand-exceptions.md) | Missed: 0 in every split. Exact: 95.90% train, 96.95% dev, 95.91% test. All 641 exceptions in train and dev are listed with a reason | Pass |
| AC-5 | The notebook, run with `nbconvert` in a new folder | Runs from top to bottom without errors | Pass |
| AC-6 | `test_dev_sample.py` | 100 unique dev IDs, each group within one question of its share, equal to the stored file when rebuilt | Pass |
| AC-7 | `test_label_ban.py`, and a deliberate violation in a copy of the project | Lint fails with `TID251` and names rule 2. CI runs the same lint step | Pass |
| AC-8 | `test_shared_ids_keep_both_questions` | All 726 shared IDs keep both questions | Pass |
| AC-9 | `test_false_years_have_no_value_and_real_numbers_survive` | 1,002 false years have no value; the 4 genuine numbers survive, including `$2,013` and `$2,014` | Pass |
| AC-10 | `test_numbers.py`, `test_pages.py` | Every shape has a test; an unreadable cell gives a reason instead of a value | Pass |
| AC-11 | `test_two_builds_are_identical` | Same checksums from two processes, and also on Windows and Linux | Pass |

## Setup from the README

Cloned from GitHub into new folders in PowerShell and WSL2, and followed the README. All 195 tests pass on both, and building the dataset changes no committed file. The clones used ports 5436 and 5435, their own Compose project names, and a password set by a script. Docker Desktop and `winget install` are still untested.

## Constitution

- **Rule 2, labels:** only `backend/app/evaluation/` names label fields inside the application, and no other application code imports it.
- **Rule 3, origin:** every number keeps its raw text, its position and an evidence ID.
- **Rule 4, fractions:** percentages are divided by 100 once, when they are read.
- **Rule 5, generated code:** there is no `eval` or `exec`.
- **Rule 6, missing:** a cell without a clear value stores the reason, and an unclear scale stays unknown.
- **Rule 7, results:** every figure comes from a stored report or a test.
- **Rule 9, test:** the test operands were counted once, after the rules were final, and only totals are stored. `scripts/profile_finqa.py` also reads test labels, for the dataset counts from Phase 1.
- **Rules 1, 8 and 10** have no code to check yet.

## Known limits

- CI does not download FinQA, so the 16 tests on the real files run only on a developer's machine.
- The import ban checks import statements. Code that opens the raw files itself, or imports by a name built at run time, needs a careful review.
- In sentences, a `2013` or `2014` may be a damaged dash. It keeps its value and is marked `may_be_dash`.
- A sign given only in words, such as "negative $ 683 million", is read as positive. A stand-alone `2019` or `2022` can be a damaged apostrophe or bullet.
