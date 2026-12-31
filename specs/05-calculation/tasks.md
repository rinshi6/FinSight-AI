# Tasks: Phase 5

**Plan:** [plan.md](plan.md)

- [x] **T1: Benchmark executor** (AC-1, part of AC-3)
  - Files: `evaluation/benchmark.py`, `pyproject.toml`, `uv.lock`
  - Test written first: `test_benchmark.py`, `test_benchmark_on_real_files.py`
  - Done when: all 8,281 gold programs match `exe_ans`
- [x] **T2: Programs, quantities and the engine** (AC-2, AC-3, AC-4)
  - Files: `calculation/program.py`, `quantity.py`, `engine.py`, `display.py`
  - Test written first: `test_engine.py`, `test_calculation_properties.py`, `test_no_code_execution.py`
  - Done when: every error code has a passing test, and random programs never crash
- [x] **T3: Engine against benchmark** (AC-5)
  - Files: `evaluation/engine_report.py`, `scripts/dataset.py`, `docs/engine-report.md`
  - Test written first: `test_engine_on_real_files.py`
  - Done when: accepted programs agree, and the refusals are listed by reason
- [x] **T4: Named formulas** (AC-6)
  - Files: `calculation/formulas.py`
  - Test written first: `test_formulas.py`
  - Done when: nine formulas match values worked out by hand
- [x] **T5: The endpoint, strict parameters and the coverage limit** (AC-7, AC-8, AC-9)
  - Files: `api/calculate.py`, `api/documents.py`, `main.py`, `scripts/check.py`, `README.md`
  - Test written first: `test_calculate_api.py`
  - Done when: a calculation on stored evidence works through the API

## Your assignment

- [ ] **A4: Add the formula `interest_coverage`**, which is operating income divided by interest expense
  - Hint: one entry in the table of formulas in `calculation/formulas.py`, and one test with a value you worked out by hand
  - Check: `uv run pytest backend/tests/unit/test_formulas.py` passes, and 200 divided by 50 displays as `4x`

## Suggested commits

1. `feat(evaluation): run programs with official semantics` covers T1
2. `feat(calculation): add typed calculation engine` covers T2
3. `feat(evaluation): compare engine with benchmark` covers T3
4. `feat(calculation): add named formulas` covers T4
5. `feat(api): add calculate endpoint` covers T5
