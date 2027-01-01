# Progress

**Current phase:** 11 · **Updated:** 1 January 2027

| Phase | Status | Evidence |
| --- | --- | --- |
| 1. Problem and system design | Done | [verification](specs/00-platform/verification.md) |
| 2. Environment and repository | Done | [verification](specs/02-setup/verification.md) |
| 3. Dataset | Done | [verification](specs/03-dataset/verification.md) |
| 4. Database and backend | Done | [verification](specs/04-backend/verification.md) |
| 5. Calculation engine | Done, owner's review open | [verification](specs/05-calculation/verification.md) |
| 6. OpenAI integration and baseline | Done, owner's review open | [verification](specs/06-model/verification.md) |
| 7. Embeddings and vector retrieval | Done, owner's review of the plan open | [verification](specs/07-retrieval/verification.md) |
| 8. Hybrid retrieval and reranking | Done, owner's review open | [verification](specs/08-hybrid/verification.md) |
| 9. LangGraph workflow | Done, owner's review open | [verification](specs/09-workflow/verification.md) |
| 10. Verification and citations | Done, owner's review open | [verification](specs/10-verification/verification.md) |
| 11. PDFs and SEC data | In progress | [spec](specs/11-pdf-sec/spec.md) |
| 12. Frontend | Not started | |
| 13. Evaluation and error analysis | Done, owner's review of the plan and of 10 notes open | [verification](specs/13-evaluation/verification.md), [report](docs/evaluation-report.md) |
| 14. Databricks (optional) | Not started | |
| 15. Observability and performance | Not started | |
| 16. Deployment | Not started | |
| 17. Documentation and interviews | Not started | |

## Phase 1 checklist

- [x] Dataset inspected and measured at a pinned commit
- [x] Official evaluator run and its behaviour recorded
- [x] Platform spec, constitution, roadmap and architecture drafted
- [x] Prices and package versions checked against official sources
- [x] Claude Code skills written
- [x] Owner has answered the [open questions](specs/00-platform/spec.md#8-owner-decisions)
- [x] Owner has approved Phase 1

## Measured results

Answer match is our own metric: the value is within 0.5% of FinQA's result. It is not an official FinQA score. Failed questions count as wrong.

| Experiment | Data | Answer match | 95% interval | Cost | Stored run |
| --- | --- | --- | --- | --- | --- |
| 1. Baseline: `gpt-6-luna` answers directly from the right page | 883 dev questions | 69.7% | 66.5% to 72.6% | $0.10 | [summary](evaluation/results/baseline_answer.v1-gpt-6-luna-low-883.json) |
| Plain: one plan, calculated by our engine, right page given | 883 dev questions | 66.0% | 62.8% to 69.1% | $0.11 | [summary](evaluation/results/plain.v3-gpt-6-luna-low-883.json) |
| Graph: as plain, and a refused plan may be corrected once | 883 dev questions | 67.2% | 64.0% to 70.2% | $0.01 more | [summary](evaluation/results/graph.v3-gpt-6-luna-low-883.json) |
| 2. The system finds three pages by meaning, and the model calculates | 883 dev questions | 40.0% | 36.8% to 43.2% | $0.18 | [summary](evaluation/results/model-semantic.v4-gpt-6-luna-low-883.json) |
| 3. As 2, with hybrid search | 883 dev questions | 41.0% | 37.8% to 44.3% | $0.15 | [summary](evaluation/results/model-hybrid.v4-gpt-6-luna-low-883.json) |
| 4. As 3, calculated by our engine | 883 dev questions | 39.5% | 36.4% to 42.8% | $0.12 | [summary](evaluation/results/plain-hybrid.v4-gpt-6-luna-low-883.json) |
| 5. As 4, and a refused plan may be corrected once | 883 dev questions | 40.9% | 37.7% to 44.2% | $0.01 | [summary](evaluation/results/graph-hybrid.v4-gpt-6-luna-low-883.json) |
| 6. As 5, with reranked search. Our product, and the system that was chosen | 883 dev questions | 41.6% | 38.4% to 44.8% | $0.23, paid by [v3](evaluation/results/search.v3-gpt-6-luna-low-883.json) | [summary](evaluation/results/search.v4-gpt-6-luna-low-883.json) |
| **Final test run: the chosen system finds the page itself** | 1,147 test questions, once | **42.0%** | 39.2% to 44.9% | $0.33 | [summary](evaluation/results/test/search.v4-gpt-6-luna-low-1147.json) |
| Baseline, right page given | 1,147 test questions, once | 72.3% | 69.6% to 74.8% | $0.12 | [summary](evaluation/results/test/baseline_answer.v1-gpt-6-luna-low-1147.json) |

The graph is 2.5 points below the baseline (95% interval 0.6 to 4.4). [Why, and what it means](specs/09-workflow/verification.md#results-on-dev).

The rule for the choice was written down before the runs: experiment 6 stays, unless 4 or 5 is clearly better. Neither is. Every one of its 516 wrong answers has a [cause](evaluation/failures/), and 60 were read one by one.

With search, the page decides. By the [stored rankings](evaluation/results/retrieval/all_pages-four-methods.json), the question's own page is among the three that are read for 563 questions, and 361 of them (64%) are answered correctly. For the other 320 it is 6, and 166 get a wrong number instead of no answer.

Answers without a warning are right in 75% of the cases, and those with one in 35%. When the evidence is taken off the page, the system gives no answer to 78 of 100 questions ([details](specs/10-verification/verification.md)).

### Search

Share of the labelled evidence that is found, within the page of each of the 883 dev questions. These are our own metrics.

| Method | Recall@1 | Recall@3 | Recall@5 | MRR | Stored run |
| --- | --- | --- | --- | --- | --- |
| Keyword | 45.2% | 69.5% | 80.4% | 0.741 | [summary](evaluation/results/retrieval/page-text-embedding-3-small.json) |
| Semantic | 47.2% | 71.8% | 81.1% | 0.765 | the same |
| Hybrid | 48.3% | 72.5% | 82.3% | 0.777 | [summary](evaluation/results/retrieval/page-four-methods.json) |
| Reranked, the default | 49.1% | 74.3% | 83.1% | 0.787 | the same |
| Best possible | 71.1% | 98.9% | 99.8% | 1 | |

Across all 2,789 pages, reranked search has the question's own page among the first five for 71.8% of the questions, and keyword search for 64.7% ([summary](evaluation/results/retrieval/all_pages-four-methods.json)).

FinQA has been public since 2021, so the model may have seen these questions.
