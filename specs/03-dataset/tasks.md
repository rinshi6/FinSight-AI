# Tasks: Phase 3

**Plan:** [plan.md](plan.md)

Each task is small enough to review in one sitting and leaves the project working. T1 comes first because the real files are needed to test anything else. The riskiest part, reading numbers, follows straight after.

- [x] **T1: Pinned download** (AC-1)
  - Files: `backend/app/ingestion/download.py`, `scripts/dataset.py`, `backend/tests/unit/test_download.py`
  - Test written first: a file with one changed byte fails, is named, and leaves nothing behind
  - Done when: the five cases in the plan pass against a local server, the real download succeeds, and a second run downloads nothing
- [x] **T2: Number scanner** (AC-10)
  - Files: `backend/app/normalization/numbers.py`, `backend/tests/unit/test_numbers.py`
  - Test written first: `23.6% ( 23.6 % )` is one number, `0.236`
  - Done when: every number shape in the spec has a test, and an unreadable cell gives a reason instead of a value
- [ ] **T3: Questions and allowlist** (AC-2, AC-8, start of AC-3)
  - Files: `backend/app/ingestion/finqa.py`, `backend/tests/unit/test_finqa.py`, `backend/tests/dataset/`, `pyproject.toml`, `scripts/check.py`, `.github/workflows/ci.yml`, `README.md`
  - Test written first: a made-up field in the source never reaches a record
  - Done when: split sizes, 2,789 pages and all 726 shared IDs are proven on the real files, a repeated key fails, and CI says that it skips the dataset tests
- [ ] **T4: Pages, dash repair and scale** (AC-9, rest of AC-10)
  - Files: `backend/app/normalization/pages.py`, `backend/tests/unit/test_pages.py`, `backend/tests/dataset/`
  - Test written first: a cell that reads `2014` is missing when the original shows a dash, and a number when the original shows `$2,014`
  - Done when: none of the 1,002 false years becomes a value, the 7 genuine numbers survive, and skipping filler text does not change any evidence ID
- [ ] **T5: Labels behind an import ban** (AC-7)
  - Files: `backend/app/evaluation/labels.py`, `pyproject.toml`, `backend/tests/unit/test_label_ban.py`, `backend/tests/unit/test_labels.py`
  - Test written first: `ruff` rejects a label import from code outside `evaluation`
  - Done when: the ban is shown to fail on a violation, and asking for `private_test` labels is an error
- [ ] **T6: Build command** (AC-11, rest of AC-3)
  - Files: `scripts/dataset.py`, `backend/tests/dataset/`
  - Test written first: two builds into different folders have the same checksums
  - Done when: one command writes pages, questions and labels, and no other field name appears in the pages or questions
- [ ] **T7: Operand report** (AC-4)
  - Files: `backend/app/evaluation/operand_report.py`, `scripts/dataset.py`, `docs/operand-exceptions.md`, `backend/tests/unit/test_operand_report.py`, `backend/tests/dataset/`
  - Test written first: a sign difference, a dropped `%` and a number not on the page each get the right reason
  - Done when: on train and dev nothing on a page is missed, at least 95% match exactly, and every exception is listed. Test totals are **not** run yet
- [ ] **T8: Tuning sample** (AC-6)
  - Files: `backend/app/evaluation/tuning_sample.py`, `evaluation/dev_sample_100.json`, `backend/tests/dataset/`
  - Test written first: rebuilding the sample gives the stored file
  - Done when: 100 unique dev IDs match dev's mix of steps and evidence sources, and the file holds IDs only
- [ ] **T9: Notebook and dataset facts** (AC-5, behaviour 22)
  - Files: `notebooks/finqa_eda.ipynb`, `pyproject.toml`, `uv.lock`, `scripts/profile_finqa.py`, `docs/dataset-analysis.md`, `.claude/skills/finqa-dataset/SKILL.md`
  - Test written first: none; the proof is running the notebook from top to bottom
  - Done when: the notebook runs without errors, and the profile script reproduces every new fact in the spec
- [ ] **T10: Final totals for test** (rest of AC-4)
  - Files: `scripts/dataset.py`, `docs/operand-exceptions.md`
  - Test written first: without `--final-test-totals`, the report never opens the test labels
  - Done when: the totals have been run once and recorded. The parsing rules are frozen from then on, whatever the result

## Your assignment

- [ ] **A2: Do harder questions need more evidence?** After T9, add a section to the notebook. Using train only, count questions by number of steps (1, 2, 3 or more) and evidence source (table, text, both). Then explain in two or three sentences what you see.
  - Hint: look up `pandas.crosstab`. Its `normalize` option turns counts into shares, which are easier to compare.
  - Check: your counts add up to 6,251. The same code on dev should give 523, 287 and 73 questions for 1, 2 and 3 or more steps.

A1 from [Phase 2](../02-setup/tasks.md) is still open too. Neither blocks the phase.

## Suggested commits

1. `docs: break Phase 3 into tasks` covers this file
2. `feat(ingestion): add pinned FinQA download` covers T1
3. `feat(normalization): add number scanner` covers T2
4. `feat(ingestion): add allowlisted questions` covers T3
5. `feat(normalization): repair dashes and record scale` covers T4
6. `feat(evaluation): add labels behind an import ban` covers T5
7. `feat(data): add dataset build command` covers T6
8. `feat(evaluation): report operand matches` covers T7
9. `feat(evaluation): add dev tuning sample` covers T8
10. `docs: add dataset notebook and facts` covers T9
11. `docs: record final operand totals for test` covers T10
