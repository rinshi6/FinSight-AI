# Tasks: Phase 8

- [x] **T1: Searches at the same moment.** Distance first in `semantic.py`. First test: eight at once on the real index. AC-1
- [x] **T2: Hybrid.** `fusion.py`, `search.py`, `/search`. First test: the formula by hand. AC-2, AC-8
- [x] **T3: Reranker.** `rerank.py`, the download command, a clear error. First test: a damaged file is refused. AC-3
- [x] **T4: Measurement.** Four methods, two scopes, intervals. First test: the own page's rank from a list of units. AC-4, AC-5, AC-7
- [x] **T5: Default and record.** Apply the rule, decision 20, docs, verification. AC-6

**Your exercise, A7:** find a dev question where hybrid ranks the evidence lower than both single methods do, and explain with the formula how that can happen. Hint: compare the `gold` ranks of one `key` in the stored `.jsonl`. You are done when your three hand-calculated scores reproduce the order.
