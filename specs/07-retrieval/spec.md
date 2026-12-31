# Phase 7: Embeddings and vector retrieval

**Status:** Approved, 31 December 2026 · **Requirements covered:** FR-07 (keyword and meaning), FR-10, FR-11, NFR-01, NFR-04, NFR-10

## Goal

The user can send a question to `POST /search` and get the sentences and table rows that fit it best, each with its ID. There are two ways to search: by the words of the question, and by its meaning.

The project also learns how good each way is. Both are measured on all 883 dev questions, so Phase 8 can decide with numbers whether combining them helps.

## Verified facts

Checked on 31 December 2026. Corpus numbers come from `data/processed/`, and the gold evidence from train and dev only.

| Fact | Consequence |
| --- | --- |
| 2,789 pages hold 80,935 units: 62,775 sentences and 18,160 table rows. A page has 29 on average, from 5 to 94 | Search within a page picks from about 29 units |
| A dev question needs 1.7 units on average, and 467 of 883 need more than one | Even a perfect search reaches only 71.1% for Recall@1, 98.9% for Recall@3 and 99.8% for Recall@5. Results are shown next to these limits |
| Picking 3 units at random finds 12.1% of the evidence | The lower end of the scale |
| All gold evidence of dev is among our units. Four dev questions need the header row | Header rows stay searchable |
| A row such as `revenue \| $ 650 \| $ 500` does not say which year is which | Rows need their column headers in the text that is searched |
| 994 rows have no label. 8,849 have a value whose scale is known | What is unknown is left out and never guessed |
| With headers, there are 66,939 different texts. The longest has 2,188 bytes | Equal texts are embedded once. None comes near the limit of 8,192 tokens, because a token is at least one byte |
| [`text-embedding-3-small`](https://developers.openai.com/api/docs/guides/embeddings) costs [$0.02 per million tokens](https://developers.openai.com/api/docs/pricing) and gives 1,536 numbers per text. The large model costs $0.13 | The whole index costs about $0.05 to $0.07, and with the large model $0.30 to $0.44 |
| One request takes [up to 2,048 texts and 300,000 tokens](https://developers.openai.com/api/reference/resources/embeddings/methods/create) | Texts are sent in batches |
| [pgvector](https://github.com/pgvector/pgvector) compares with every row by default and then finds the true nearest. An HNSW index is faster but can miss some. Our database has version 1.0.0 | Exact search first. See the choices below |
| Loading the dataset again deletes and recreates all evidence units | Embeddings must survive this, or every load would be paid for again |
| [`bm25s`](https://pypi.org/project/bm25s/) 0.3.18 is under the MIT licence and needs only NumPy | Decision 8 still holds |

## Behaviour

### The text that is searched

1. A sentence is searched as it stands.
2. A table row is searched as a text that names its row label and, for each value, the column header. If the page states a unit or scale for the row, the text says so. Years are part of the headers.
3. If a label, header or unit is missing on the page, the text leaves it out.
4. This text is only for finding a unit. Results and calculations use the original unit with its cells.

### Building the index

5. One command embeds every text that has no embedding yet. It prints the expected price first, and refuses to start above $0.25 without an explicit approval.
6. An embedding belongs to a text and a model. The same text on two pages is embedded once, and loading the dataset again keeps all embeddings.
7. Running the command again without changes makes no call and costs nothing. After an interruption, it continues where it stopped.
8. Only pages are embedded. Questions of the test splits are not sent anywhere before the final run.

### Searching

9. `POST /api/v1/search` takes a question, a method (`keyword` or `semantic`), the number of results (1 to 20, normally 5), and optional filters: document ID, ticker and fiscal year.
10. It returns the units in order, each with its rank, score, ID, document, kind and original text, plus the cost of the search. Scores of different methods cannot be compared, and the description says so.
11. The same search gives the same order every time. Equal scores are ordered by document and position.
12. A keyword search returns only units that share a word with the question. If nothing fits, the list is empty.
13. Keyword search works without an API key and costs nothing. Semantic search without a key answers 503 with `model_not_configured`, and before the index is complete, 503 with `index_not_ready`. It never searches half an index silently.
14. An unknown document ID gives 404, as elsewhere.
15. Every embedding call goes through the gateway and is recorded with its model, tokens, price and latency. The budget rules from Phase 6 apply.

### Measuring

16. One command measures both methods on all 883 dev questions, within the page of each question. Results for other pages are not counted, because FinQA labels only one page.
17. It reports, for each method:
    - **Recall@1, @3 and @5:** the share of a question's gold units among the first 1, 3 or 5 results, averaged over all questions
    - **All found@5:** the share of questions with every gold unit among the first 5
    - **MRR:** 1 divided by the rank of the first gold unit, averaged. No hit counts as 0
18. The difference between the methods comes with a paired 95% interval. If the interval includes zero, the report says that there is no clear difference.
19. Results are split by evidence in text, table or both. A failed search stays in the count as a miss.
20. The run is stored with its settings, commit, checksum and the ranking for each question. These are our own metrics and are labelled so.

## Acceptance criteria

AC-1 to AC-3 come from the roadmap.

| ID | Criterion | Proof |
| --- | --- | --- |
| AC-1 | Each table row keeps its headers, year, unit and row label | Unit tests on invented tables, and a dataset test: every labelled value of all 18,160 rows appears in the row's text next to its header |
| AC-2 | Building the index a second time makes no embedding calls, also after the dataset was loaded again | Integration test that counts calls, and the real command run twice |
| AC-3 | Recall@1, @3, @5 and MRR on dev for keyword and semantic search, for all 883 questions | Stored run, and a test that recalculates the totals from the stored rankings |
| AC-4 | `POST /search` returns ranked units with their IDs for both methods and every filter, and each error of statements 13 and 14 | Integration tests with planned embeddings, and a few real searches |
| AC-5 | An identical search gives an identical order | Integration test with equal scores, and the measurement run twice |
| AC-6 | No label can influence the index or a search | Unit test with planted labels, and the import ban from Phase 3 |
| AC-7 | Every embedding call is recorded with tokens, price and latency, and a run over its budget is stopped before the call | Unit and integration tests |
| AC-8 | The API's login can read embeddings but not change them, and still cannot read the `eval` schema | Permission tests |
| AC-9 | The latency of a search is reported for both methods, within a page and across all pages | Stored measurement |

## Out of scope

- Combining both methods, reranking, and measuring how well the right page is found among all 2,789 (Phase 8). `/search` can already search all pages, but this phase makes no claim about its quality.
- Answering from search results. `/chat` still needs one document ID, until a search strategy is chosen in Phase 8.
- Experiments 2 to 6, uploads and PDFs
- Any run on test

## Choices made

- **One unit is one sentence or one table row.** FinQA labels its evidence in exactly these pieces, so the score is precise. **Cost:** a sentence that needs its neighbour can be missed. Larger pieces could be tried later.
- **The small embedding model.** The large one costs 6.5 times as much, and its index would need your approval. On OpenAI's general benchmark, it scores 64.6% against 62.3%. A comparison makes sense only if meaning search turns out to matter.
- **Exact search, no HNSW index yet.** This departs from the architecture, which names HNSW. Within one page there are about 29 rows to compare, so an index brings nothing. Across all pages, AC-9 measures the time first. An approximate index could also hide a bad result: nobody could tell whether the model or the index missed it.
- **Embeddings are stored by text, not by evidence unit.** This also departs from the architecture's table. It is what makes a second load free.

## Constitution check

- **Rules 1, 3 to 5:** search finds evidence and calculates nothing.
- **Rule 2:** only page text and the question are embedded. Gold evidence is used only for scoring.
- **Rule 6:** missing headers and units are left out, not guessed. An incomplete index is an error.
- **Rules 7 to 10:** stored runs, failures in the count, dev only, and our own metrics labelled.
- **Rule 14:** `bm25s` and the pgvector client for Python get their reasons in the plan.
- **Rule 15:** the estimate is below $0.10 for the whole phase, and the command checks it.
- **Rules 16 and 17:** page text is only compared, never followed. The key stays in the gateway.

## Open questions

None. The departures from the architecture are listed under "Choices made", and approving this spec approves them.
