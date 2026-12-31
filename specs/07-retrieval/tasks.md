# Tasks: Phase 7

**Plan:** [plan.md](plan.md)

- [ ] **T1: Search text** (AC-1, AC-6)
  - Files: `retrieval/search_text.py`, migration `0003`, `documents/store.py`, `documents/tables.py`
  - Test written first: `test_search_text.py`
  - Done when: every row in the database carries its headers, and `load` fills both new columns
- [ ] **T2: Embeddings through the gateway** (AC-7)
  - Files: `llm/gateway.py`, `llm/prices.py`, `core/settings.py`
  - Test written first: `test_gateway.py`
  - Done when: a batch of texts gives vectors with a price, or a recorded failure
- [ ] **T3: The index** (AC-2, AC-8)
  - Files: `retrieval/tables.py`, `retrieval/index.py`, `scripts/embed.py`
  - Test written first: `test_index.py`, `test_permissions.py`
  - Done when: the real index is built, and building it again makes no call
- [ ] **T4: Both searches and the endpoint** (AC-4, AC-5)
  - Files: `retrieval/keyword.py`, `retrieval/semantic.py`, `retrieval/search.py`, `api/search.py`
  - Test written first: `test_search_api.py`
  - Done when: `/search` ranks evidence with both methods and every filter
- [ ] **T5: Measurement** (AC-3, AC-9)
  - Files: `evaluation/retrieval.py`, `scripts/evaluate_retrieval.py`
  - Test written first: `test_retrieval_metrics.py`
  - Done when: both methods are measured on all 883 dev questions, and the result is stored

## Your assignment

- [ ] **A6: Find five dev questions that keyword search misses and semantic search finds,** and say in one sentence each why
  - Hint: `evaluation/results/retrieval/` has the rank of each gold unit for both methods
  - Check: send the question to `/search` with both methods. The reason should be visible in the words that the question and the unit share

## Suggested commits

1. `feat(retrieval): give each unit a text for searching` covers T1
2. `feat(llm): embed texts through the gateway` covers T2
3. `feat(retrieval): build the embedding index` covers T3
4. `feat(api): add search endpoint` covers T4
5. `feat(evaluation): measure keyword and semantic search` covers T5
