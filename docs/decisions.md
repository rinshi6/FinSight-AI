# Architecture decisions

Newest last. Superseded entries stay, with a link to the entry that replaced them. Entries 1 to 13 were accepted on 31 December 2026. Entries 15 and 16 were accepted with the Phase 4 plan, the same day. Entries from 17 on were approved in advance with Phases 5 and 6, and the owner has not reviewed them yet.

## 1. Modular monolith
One backend with separate modules. **Instead of:** 16 services. **Because:** one developer, one database, and no measured scaling need. **Cost:** module boundaries depend on discipline, so an import check in CI enforces them.

## 2. Ratios are stored as fractions
30% is stored as `0.30`, and ×100 happens only at display. **Instead of:** the brief's `multiply(#1, 100)` step. **Because:** FinQA stores 90.3% of percent answers as fractions. **Cost:** about 3.5% of percent questions use the other scale and may be scored wrong.

## 3. Two executors for one program
A strict `Decimal` engine for users and an adapter with the official script's float behaviour for the benchmark. **Instead of:** one engine for both. **Because:** the official script ignores units and requires exact float equality after rounding. **Cost:** a second small executor, tested on all 8,281 gold programs.

## 4. Typed programs, not generated code
The model fills in a schema of operations and operands. **Instead of:** letting it write Python in a sandbox. **Because:** each operand can be traced and checked, and nothing untrusted runs. **Cost:** a question that needs an unsupported operation is refused.

## 5. Two retrieval tracks
Within-page and corpus-wide results are reported separately. **Because:** `gold_inds` only labels one page, and other pages may also contain a valid answer. **Cost:** two reports.

## 6. Deterministic steps by default
One model call per standard question and at most one retry. **Instead of:** ten LLM agents. **Because:** parsing, search, arithmetic and checking have exact implementations. **Cost:** a less eye-catching diagram. The measured comparison is the better interview story.

## 7. Model chosen by configuration
Use `gpt-6-luna` everywhere, and test `gpt-6.2-sol` only on the 100-question sample. **Instead of:** starting with the flagship. **Because:** Luna's list price is one twentieth of Sol's, and the accuracy gap on this task is unknown until measured. **Cost:** prompts may need separate tuning for each model.

## 8. PostgreSQL with pgvector, and BM25 in process
Vectors live in PostgreSQL and keyword search uses `bm25s`. **Instead of:** a separate search engine, or PostgreSQL full-text search. **Because:** PostgreSQL's built-in ranking is not BM25, and 2,789 pages fit easily in memory. **Cost:** revisit when SEC filings enlarge the corpus.

## 9. pdfplumber and Docling before PyMuPDF
**Because:** PyMuPDF is offered under AGPL or a commercial licence, which conflicts with an MIT project offered as a network service. Docling is MIT. **Cost:** PyMuPDF is fast; Phase 11 will measure whether that matters.

## 10. LangGraph from Phase 9
Phases 6 to 8 use plain Python functions, which later become graph nodes. **Because:** a plain baseline shows whether the graph adds anything. LangChain is used only where LangGraph requires it. **Cost:** some rewiring in Phase 9.

## 11. One test run per release candidate
All tuning happens on dev. **Because:** repeated looks at test turn it into a second dev set. **Cost:** a surprise at the end stays in the report.

## 12. `uv` with Python 3.12, and PostgreSQL on port 5434
**Because:** the system Python is often a different version, and ports 5432 and 5433 are commonly taken by other PostgreSQL installations. `uv` pins the interpreter and dependencies on both Windows and WSL2. **Cost:** a non-default port to remember.

## 13. Testing costs as little as possible
Automated tests never call the API. Tuning uses 100 dev questions, not 200, and single-call experiments go through the half-price Batch API. **Instead of:** the first plan of about $25. **Because:** the owner asked for minimum cost. **Cost:** at around 70% accuracy, 100 questions give a margin of about ±9 points, so tuning runs catch large problems only. Decisions still use all 883 dev questions, at about ±3 points.

## 14. Processed data is JSON Lines, not Parquet
Each line is one page, question or label. **Instead of:** Parquet, as first drawn in the architecture. **Because:** the records are nested and hold exact decimals, both simple in JSON, and all pages parse in seconds. It also avoids a dependency. **Cost:** larger files, and slower analysis than a columnar format. Phase 14 can convert them for Spark.

## 15. Two database logins
The API logs in as `finsight_app`, which can only read the tables it needs. The owner's login is used by the setup and loading commands. **Instead of:** one login for everything. **Because:** the container's default login is a superuser, and superusers skip every permission check, so the labels would be readable. **Cost:** a second password in `.env`, and an explicit permission for every new table.

## 16. Table descriptions instead of ORM classes
SQLAlchemy describes the tables and builds the queries, and our own evidence types carry the data. **Instead of:** SQLAlchemy's ORM. **Because:** the types exist since Phase 3 and never change after loading, so tracking changes to them has no use. **Cost:** a few lines that turn rows into objects. Reconsider when a phase edits records often, which is likely in Phase 12.

## 17. An unknown scale never mixes with a known one
The engine refuses to add, subtract or compare a value "in millions" and one whose scale the page does not state. **Instead of:** treating them as equal, with a warning. **Because:** the guess can be wrong by 1,000 times, and the result would look normal. **Cost:** all unit and scale rules together refuse 5.4% of FinQA's gold programs. [Decision 21](#21-a-division-within-one-column-shares-its-scale) relaxes this in one case.

## 18. Flex processing for experiments
Single-call experiments use the Flex tier. **Instead of:** the Batch API, as decision 13 said. **Because:** both cost half, and Flex answers directly, so there is no upload, no polling and no wait of up to 24 hours. **Cost:** OpenAI is winding Flex down. The tier is a setting, so the Batch API can replace it when that happens.

## 19. Exact vector search, and embeddings stored by text
Every meaning search compares the question with all units in scope, and an embedding belongs to a text and not to an evidence unit. **Instead of:** an HNSW index, and an `evidence_unit_id` in the table, as first drawn. **Because:** an exact search over the whole corpus takes 0.6 seconds at the median, about as long as the embedding call before it, and an approximate one can miss the best unit without anyone noticing. Storing by text means that a reload of the dataset does not pay for embeddings again. **Cost:** the time grows with the corpus, so the choice must be measured again when SEC filings arrive.

## 20. Reranked search is the default
Keyword and semantic rankings are combined by position, and a small local model adds a third vote for the best 30. **Instead of:** hybrid search without that model. **Because:** the rule was fixed before the results, and on 883 dev questions reranking finds the right page among the first five 1.9 points more often than hybrid (95% interval 0.6 to 3.3), and is not clearly better or worse within a page. **Cost:** a 91 MB download and a quarter of a second for each search, but no paid call. The model runs in `onnxruntime`, because `sentence-transformers` needs `torch`, which is gigabytes larger on Linux.

## 21. A division within one column shares its scale
If one cell of a table column states its scale and another cell of the same column does not, a division may use the known scale for both, and the answer says so. Words such as "approximately" around a cited number are ignored. **Instead of:** refusing both, as decision 17 did. **Because:** on 883 dev questions these refusals were often our own fault. Relaxing them made 15 more answers right and none wrong in the plain pipeline. Sums, other columns and sentences stay strict. **Cost:** a column that really mixes scales would give a wrong ratio, with only the note as a warning. The rule was found by reading dev failures, so the gain on dev may be a little too high.

## 22. Checks explain themselves, and no answer is called verified
Cited numbers are read again and the result is calculated twice. If that fails, there is no answer. Checks on the question, such as the year, only add a warning. **Instead of:** the status `verified`, rejecting every flagged answer, and separate tables for answers, steps and citations. **Because:** a quarter of the answers that pass every check are still wrong, 8 of 23 flagged ones are right, and the whole answer is already stored as JSON in `query`. **Cost:** the user has to read the warning, and a query over all citations has to look into the JSON.

## 23. One cent is the limit for a question
Before each call, the highest possible price must fit into what is left of $0.01. **Instead of:** $0.005, the limit until Phase 10. **Because:** at the normal price, that limit refused 6 of 883 dev questions with three pages, and left no room for a second plan on 89. At the half price of our experiments both numbers were 0, so the product was stricter than what we measured. The pages for this count came from keyword search. **Cost:** a question can cost twice as much in the worst case. A typical one still costs less than a tenth of a cent.

## 24. The full system stays, and experiments run with a command
Plan, second plan and reranked search stay as they are. **Instead of:** a simpler system without the second plan or without reranking. **Because:** the rule was written down before the experiments, and neither simpler system is clearly better ([report](evaluation-report.md)). On test, the system reaches 42.0%. **Cost:** reranking needs four processor threads for each search, and its gain of 0.7 points on dev is not certain. Phase 15 measures what it costs under load.

Experiments run with `scripts/evaluate.py`. **Instead of:** the planned endpoints under `/evaluations`. **Because:** the API's login may not read the labels, and a web request should not be able to start a paid run. **Cost:** there is no page for starting experiments.

## 25. Our own table reader on pypdfium2
Words, lines and columns are rebuilt from the positions of the letters. **Instead of:** `pdfplumber` and Docling, as decision 9 said. **Because:** both table methods of `pdfplumber` failed on the balance sheets of Apple and Coca-Cola, and it needs about three minutes for a report that `pypdfium2` reads in 9 seconds. Docling needs `torch`. **Cost:** we maintain the rules ourselves, and they know only tables whose numbers are aligned on the right. Docling comes back if they fail the tables checked by hand.

## Technology choices

Versions are the latest on PyPI on 31 December 2026, and all of them support Python 3.12. They are pinned when first installed.

| Need | Choice | Version | Main alternative and why not |
| --- | --- | --- | --- |
| API | FastAPI, Pydantic | 0.170.8, 2.14.4 | Django: more than an API needs |
| Database access | SQLAlchemy, Alembic, psycopg | 2.1.10, 1.20.1, 3.3.11 | Raw SQL: no migrations |
| Vectors | pgvector | 0.5.1 | Qdrant: a second store to run |
| Keyword search | bm25s | 0.3.18 | rank-bm25: simpler, slower |
| Model access | openai | 3.77.0 | A wrapper library: hides cost and response detail |
| Workflow | langgraph | 1.3.6 | Own state machine: rebuilds retries and state |
| Reranking | onnxruntime with `ms-marco-MiniLM-L6-v2` | 1.32.0 | Hosted reranker: another paid service. `sentence-transformers`: needs `torch` |
| Data | JSON Lines; pandas in notebooks | 3.1.2 | Spark locally: heavy for 9,200 rows |
| Tests | pytest, hypothesis | 9.2.0, 6.179.0 | |
| Lint and types | ruff, mypy | 0.17.8, 2.5.0 | |
| Tracing | langfuse | 5.4.0 | Phase 15; database rows are enough before that |
| LLM evaluation | ragas, deepeval | 0.4.4, 4.3.7 | Not used: code computes every metric |
