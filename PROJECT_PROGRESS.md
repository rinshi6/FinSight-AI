# Progress

**Current phase:** 7, tasks written · **Updated:** 31 December 2026

| Phase | Status | Evidence |
| --- | --- | --- |
| 1. Problem and system design | Done | [verification](specs/00-platform/verification.md) |
| 2. Environment and repository | Done | [verification](specs/02-setup/verification.md) |
| 3. Dataset | Done | [verification](specs/03-dataset/verification.md) |
| 4. Database and backend | Done | [verification](specs/04-backend/verification.md) |
| 5. Calculation engine | Done, owner's review open | [verification](specs/05-calculation/verification.md) |
| 6. OpenAI integration and baseline | Done, owner's review open | [verification](specs/06-model/verification.md) |
| 7. Embeddings and vector retrieval | In progress | [spec](specs/07-retrieval/spec.md) |
| 8. Hybrid retrieval and reranking | Not started | |
| 9. LangGraph workflow | Not started | |
| 10. Verification and citations | Not started | |
| 11. PDFs and SEC data | Not started | |
| 12. Frontend | Not started | |
| 13. Evaluation and error analysis | Not started | |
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

FinQA has been public since 2021, so the model may have seen these questions.
