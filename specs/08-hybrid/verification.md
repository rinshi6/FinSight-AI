# Phase 8 verification

Checked on 1 January 2027 on Windows 11 with Python 3.12. The measurement names commit `ef2b5a7`.

| ID | Criterion | Proof | Result |
| --- | --- | --- | --- |
| AC-1 | Eight searches across all pages at once succeed | `test_searches_at_once.py` on the real index. Before the repair, 14 of 16 failed with four at once | Pass |
| AC-2 | Hybrid follows the formula | `test_fusion.py` against scores worked out by hand, and `test_search_api.py` for filters, order and the number of calls | Pass |
| AC-3 | The reranker is pinned, and a missing or damaged file is an error | `test_rerank.py`, `test_search_api.py` | Pass |
| AC-4 | Four methods compared on 883 questions, with intervals | [Stored run](../../evaluation/results/retrieval/page-four-methods.json), recalculated by `test_stored_retrieval.py` | Pass |
| AC-5 | Results across all pages, separately | [Stored run](../../evaluation/results/retrieval/all_pages-four-methods.json), recalculated by the same test | Pass |
| AC-6 | The default follows the rule | [Decision 20](../../docs/decisions.md), and a test that compares it with the stored choice | Pass |
| AC-7 | Time of each method | In both stored runs | Pass |
| AC-8 | Labels and budget | `test_label_ban.py`, `test_search_api.py` | Pass |

## Results on dev

These are our own metrics.

**Within the page of the question**

| | Keyword | Semantic | Hybrid | Reranked | Best possible |
| --- | --- | --- | --- | --- | --- |
| Recall@1 | 45.2% | 47.2% | 48.3% | 49.1% | 71.1% |
| Recall@3 | 69.5% | 71.8% | 72.5% | 74.3% | 98.9% |
| Recall@5 | 80.4% | 81.1% | 82.3% | 83.1% | 99.8% |
| MRR | 0.741 | 0.765 | 0.777 | 0.787 | 1 |
| Median time | 8 ms | 61 ms | 61 ms | 317 ms | |

**Across all 2,789 pages: the question's own page is among the first**

| | Keyword | Semantic | Hybrid | Reranked |
| --- | --- | --- | --- | --- |
| 1 | 40.0% | 36.8% | 44.4% | 44.1% |
| 3 | 57.6% | 59.6% | 62.2% | 63.8% |
| 5 | 64.7% | 66.6% | 69.9% | 71.8% |
| 10 | 74.1% | 76.3% | 78.4% | 79.1% |
| Median time | 6 ms | 602 ms | 603 ms | 849 ms |

Times leave out the embedding call, which takes 424 ms at the median.

**Differences at 5 results, in points, with 95% intervals**

| | Within the page | Across all pages |
| --- | --- | --- |
| Hybrid minus keyword | +1.9 (0.6 to 3.3) | +5.2 (2.8 to 7.5) |
| Hybrid minus semantic | +1.2 (0.1 to 2.4) | +3.3 (0.9 to 5.7) |
| Reranked minus keyword | +2.7 (1.3 to 4.2) | +7.1 (4.8 to 9.5) |
| Reranked minus semantic | +2.0 (0.9 to 3.1) | +5.2 (2.9 to 7.5) |
| Reranked minus hybrid | +0.8 (-0.1 to 1.6), not clear | +1.9 (0.6 to 3.3) |

- **Combining helps most where the search is hardest.** Within one page the gain is small. Among all pages it is 3 to 7 points.
- **Across all pages, 28% of the questions still miss their page in the first five.** Many do not name their company, and another page can hold the same fact, so this is a lower bound.

## Changed during the work

- Searches across all pages now calculate the distance before the join. One search takes 0.6 instead of 0.35 seconds, and searches at the same time no longer fail.
- The computer crashed during the first measurement, and its Linux disk had to be repaired. The cause is not known. The repeat used half as many threads. It gave the same keyword and semantic rankings as Phase 7 for all 883 questions.
- The secret scan took the public checksum of `tokenizer.json` for a key. Only this finding is allowed, in `.gitleaksignore`.

## Known limits

- Reranking uses four processor threads for a quarter of a second. Phase 15 measures what that means for many users.
- The reranking test with the real model runs only where the model is downloaded, so not in CI.
- Spec and plan were approved in advance, so the owner's review is still open.
