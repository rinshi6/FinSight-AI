# Phase 7 verification

Checked on 31 December 2026 at commit `9a5a0e0`, on Windows 11 with Python 3.12.14. The full check ran again for this record.

| ID | Criterion | Proof | Result |
| --- | --- | --- | --- |
| AC-1 | Rows keep headers, year, unit and label | `test_search_text.py`, and `test_search_text_on_real_files.py` for all 15,371 rows below a header | Pass |
| AC-2 | A second build makes no embedding calls | `test_index.py`, and the real command: 66,986 texts for $0.048, then 0 texts after the dataset was loaded again | Pass |
| AC-3 | Recall@1, @3, @5 and MRR for both methods on 883 questions | [Stored run](../../evaluation/results/retrieval/page-text-embedding-3-small.json). `test_stored_retrieval.py` recalculates the totals from the ranks | Pass |
| AC-4 | `/search` with both methods, every filter and every error | `test_search_api.py`: 29 tests, and five real searches | Pass |
| AC-5 | Identical searches give an identical order | A test with equal scores, and the measurement repeated: the same ranking for all 883 questions, at $0 | Pass |
| AC-6 | No label influences index or search | `test_label_ban.py`: the application cannot import the labels. The search text is built from the page type, which has no label field | Pass |
| AC-7 | Calls are recorded and stay within the budget | `test_gateway.py`, `test_index.py`, `test_search_api.py` | Pass |
| AC-8 | The API reads embeddings and cannot change them | `test_permissions.py`, `test_index.py` | Pass |
| AC-9 | Latency for both methods, in a page and across all pages | In the stored run, see below | Pass |

## Results on dev, within the page

These are our own metrics.

| | Keyword | Semantic | Best possible |
| --- | --- | --- | --- |
| Recall@1 | 45.2% | 47.2% | 71.1% |
| Recall@3 | 69.5% | 71.8% | 98.9% |
| Recall@5 | 80.4% | 81.1% | 99.8% |
| All evidence in the first 5 | 69.1% | 69.1% | |
| MRR | 0.741 | 0.765 | 1 |

- **Semantic search is slightly better at 3 results:** 2.4 points, with a 95% interval from 0.4 to 4.3. At 1 and 5 results there is no clear difference.
- **They miss different things.** On 61 questions only keyword search finds all evidence in the first 5, and on 61 others only semantic search does. This is the reason to combine them in Phase 8.
- **Evidence in both text and table is the hardest:** Recall@5 is 65% and 68%.
- **Even with 5 results, 31% of the questions lack some evidence.** Sending the whole page avoids this, and pages are short. Search has to earn its place where the page is not known.

| Milliseconds, median (P95) | Within a page | All 2,789 pages |
| --- | --- | --- |
| Keyword | 8 (12) | 7 (8) |
| Semantic, without the embedding call | 60 (65) | 248 (343) |
| Embedding call | 424 (537) | the same |

## Choice made on train

On 2,084 training questions, the headers in the search text raised the Recall@3 of keyword search from 59.8% to 68.3%. Removing word endings changed it by less than one point, so it was left out. This was a quick comparison without a stored run, so these numbers are for the record of the decision only.

## Constitution

- **Rules 1 and 3:** search returns printed text and IDs, and calculates nothing.
- **Rule 2:** labels are read only by `evaluation/` and the measuring command.
- **Rule 6:** an incomplete index is an error. `/search` never returns a partial result silently.
- **Rules 7 to 10:** the run names its commit and checksum, a failed search counts as a miss, only dev was used, and the metrics are labelled as ours.
- **Rule 15:** the phase cost $0.049.

## Changed during the work

- The plan expected an exact search over all pages to take under 0.1 seconds, from a test with random vectors. The real one takes 0.25 seconds. It is still faster than the embedding call before it, so the choice stands.

## Known limits

- The first keyword search after a start takes 3 seconds, because the index is built then.
- Nothing is claimed about finding the right page among all. That is Phase 8.
- The plan was approved in advance, so the owner's review is still open.
