# Roadmap and acceptance criteria

Each phase gets a folder, `specs/NN-name/`, containing `spec.md`, `plan.md` and `tasks.md`. A phase is finished when every criterion below passes and its evidence is linked in [PROJECT_PROGRESS.md](../PROJECT_PROGRESS.md).

## Six-week MVP

The weeks are set by your learning and review pace, assumed to be 12–15 hours each.

| Week | Phases | You can demonstrate |
| --- | --- | --- |
| 1 | 2, 3 | A clean setup and a leak-proof dataset loader |
| 2 | 4 (core), 5 | A calculator that reproduces every gold result |
| 3 | 6 | Cited answers and the first measured baseline |
| 4 | 7, 8 | Retrieval strategies compared on Recall@K |
| 5 | 9, 10 | A verified agentic workflow that can abstain |
| 6 | 13 (MVP part) | A six-experiment report with error analysis |

Phase 13 runs before 11 and 12 for the MVP. If time runs short, cut in this order: reranking, then the corpus-wide track. Do not cut verification or error analysis.

## Acceptance criteria by phase

### Phase 1: Problem and system design
- [x] The owner has approved the platform spec, constitution and architecture
- [x] Every dataset number is reproduced by `scripts/profile_finqa.py`
- [x] The open questions in the platform spec are answered

### Phase 2: Environment and repository
- [x] A fresh clone reaches passing tests using only the README, in PowerShell and in WSL2
- [x] Lint, type check and tests run in CI on each push
- [x] `docker compose up` starts PostgreSQL with pgvector, and the health endpoint reports it
- [x] `.env.example` is complete, and the app fails with a clear message when a setting is missing

### Phase 3: Dataset
- [x] The download is pinned to a commit and fails on a checksum mismatch
- [x] Split sizes are 6,251 / 883 / 1,147 / 919
- [x] A test proves inference records contain only allowlisted fields
- [x] Every numeric operand in the gold programs that appears on its page is parsed to the same value, and exceptions are listed
- [x] The EDA notebook runs from top to bottom
- [x] A fixed 100-question dev tuning sample, stratified by steps and evidence source, is stored by ID

### Phase 4: Database and backend
- [x] Migrations apply to an empty database and roll back
- [x] The application's database role cannot read the `eval` schema, and a test proves it
- [x] List endpoints paginate, and errors share one format with a request ID

### Phase 5: Calculation engine
- [x] All 8,281 gold programs match `exe_ans` under official semantics
- [x] Invalid programs return a typed error for division by zero, bad references, unknown operations and unit or currency mismatch
- [x] Property-based tests cover the parser and executor
- [x] A code scan finds no `eval` or `exec`

### Phase 6: OpenAI integration and baseline
- [x] Model IDs, prices and features are re-checked against official docs on the day of implementation
- [x] Experiment 1 has one prediction for each of the 883 dev questions
- [x] The official evaluator and our wrapper agree on `example_predictions.json` (execution 0.7000, program 0.6876)
- [x] Every call records tokens, cost, latency, model and prompt version
- [x] Unit and integration tests make no API calls, and a test fails if one tries
- [x] Repeating an identical run is served from the response cache at no cost
- [x] A question that would exceed its budget is stopped, and a test proves it

### Phase 7: Chunking, embeddings, vector retrieval
- [x] Each table row keeps its headers, year, unit and row label
- [x] Re-running ingestion makes no embedding calls
- [x] Recall@1, @3 and @5 and MRR are reported on dev for keyword and semantic retrieval

### Phase 8: Hybrid retrieval and reranking
- [x] Hybrid and reranked retrieval are compared with both single methods, with confidence intervals
- [x] The default strategy is chosen by dev results and recorded as a decision
- [x] Corpus-wide results are reported separately from page-level results

### Phase 9: LangGraph workflow
- [x] A simple question uses at most two model calls
- [x] Retries, timeouts and the cost cap each have a test
- [x] The graph matches or beats the plain pipeline on dev, or the report explains why not

### Phase 10: Verification and citations
- [x] Every cited value is re-read from its source and matches
- [x] A seeded-error test set (wrong year, sign, scale, unit, citation) is built, and the detection rate is reported for each type
- [x] Abstention precision is reported, along with how many correct answers verification wrongly rejects

### Phase 11: PDFs and SEC data
- [ ] Extraction accuracy is measured on at least 20 hand-checked tables
- [ ] Citations open the right page
- [ ] File type, size and page limits are enforced, and an injection test document changes nothing
- [ ] SEC access terms are re-checked and rate limits enforced in code

### Phase 12: Frontend
- [ ] Clicking a citation highlights its source
- [ ] Comparison refuses incompatible units, currencies or periods, and says why
- [ ] Every figure in an exported report has a source
- [ ] One user cannot read another's documents, and a test proves it
- [ ] Key pages pass an automated accessibility check in light and dark mode

### Phase 13: Evaluation and error analysis
- [x] Six experiments are complete on dev, by question category, with confidence intervals
- [x] Every failure is assigned a category, and at least 50 are reviewed by hand (60, read by Claude; the owner's check of 10 is open)
- [x] The chosen configuration is run once on test
- [x] The report states the contamination caveat and the reference scores

### Phase 14: Databricks (optional)
- [ ] Gold-layer outputs match the local pipeline on row counts and key aggregates
- [ ] A second run with no new data changes nothing

### Phase 15: Observability and performance
- [ ] One trace shows every step of a question with its cost
- [ ] A load test reports throughput and P95 latency, and the largest bottleneck is fixed and re-measured

### Phase 16: Deployment
- [ ] CI builds, tests and scans the images
- [ ] Infrastructure can be created and destroyed from code
- [ ] The monthly cost estimate is approved before anything is created

### Phase 17: Documentation and interviews
- [ ] A stranger can run the demo from the README
- [ ] Every résumé number links to a stored run
