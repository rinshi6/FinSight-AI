# Tasks: Phase 6

**Plan:** [plan.md](plan.md)

- [x] **T1: Gateway** (AC-1, AC-4, AC-5, AC-6, AC-7, AC-9)
  - Files: `llm/prices.py`, `llm/gateway.py`, `llm/prompts.py`, `core/settings.py`, `.env.example`, `tests/conftest.py`
  - Test written first: `test_gateway.py`, `test_network_guard.py`
  - Done when: each outcome is recorded with its price, and a call over budget is never made
- [x] **T2: Official evaluator and our metrics** (AC-3)
  - Files: `evaluation/official.py`, `evaluation/metrics.py`, `ingestion/download.py`
  - Test written first: `test_official.py`, `test_metrics.py`
  - Done when: script and wrapper both give 0.7000 and 0.6876
- [x] **T3: Evidence, prompts and the answer** (AC-8, AC-10)
  - Files: `workflow/evidence_text.py`, `workflow/answer.py`, `prompts/`, `calculation/engine.py`
  - Test written first: `test_evidence_text.py`, `test_answer.py`
  - Done when: a planned reply becomes a cited answer or an abstention with a reason
- [ ] **T4: Records and the endpoint** (AC-4, AC-8)
  - Files: migration `0002`, `workflow/tables.py`, `workflow/store.py`, `api/chat.py`
  - Test written first: `test_chat_api.py`, `test_permissions.py`
  - Done when: a question through the API leaves its calls and cost in the database
- [ ] **T5: Experiment 1** (AC-2, AC-6, AC-11)
  - Files: `evaluation/baseline.py`, `evaluation/experiment.py`, `scripts/evaluate.py`
  - Test written first: `test_experiment.py`
  - Done when: 10, 100 and 883 questions have run, and the summary is in the repository

## Your assignment

- [ ] **A5: Read ten wrong answers** of the stored run and give each one a failure category from the evaluation protocol
  - Hint: `evaluation/results/` has the predictions, and `GET /documents/{id}` shows the page
  - Check: compare your categories with the automatic ones for scale and sign. Where you disagree, one of you is wrong

## Suggested commits

1. `feat(llm): add model gateway with budget and cache` covers T1
2. `feat(evaluation): wrap the official evaluator` covers T2
3. `feat(workflow): answer questions with a program` covers T3
4. `feat(api): add chat endpoint` covers T4
5. `feat(evaluation): run experiment 1` covers T5
