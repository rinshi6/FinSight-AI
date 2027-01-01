# Architecture

**Status:** Approved, 31 December 2026. The reasons behind each choice are in [docs/decisions.md](docs/decisions.md), and the dataset facts are in [docs/dataset-analysis.md](docs/dataset-analysis.md).

The central idea: **the model proposes, code disposes.** The model turns a question and some evidence into a typed calculation program. Code checks that program, runs it, verifies it, and formats the answer.

## 1. High-level design

One deployable backend, split into modules with explicit interfaces.

```mermaid
flowchart TB
    client["API client, later the Next.js dashboard"] --> api["API layer: FastAPI"]
    api --> flow["Workflow: orchestration and budgets"]
    flow --> rag["Retrieval"]
    flow --> llm["LLM gateway"]
    flow --> calc["Calculation engine"]
    flow --> ver["Verification"]
    flow --> ans["Answers and citations"]
    ingest["Ingestion: FinQA, later PDF and SEC"] --> norm["Normalisation"]
    norm --> store[("PostgreSQL and pgvector")]
    rag --> store
    flow --> store
    llm --> openai["OpenAI API"]
    evalm["Evaluation"] --> flow
    evalm --> labels[("eval schema: labels")]
```

Only the evaluation module can reach the labels. It calls the workflow like any other client and compares the result afterwards.

### How the 16 requested services map to modules

| Module | Services covered | Built in phase |
| --- | --- | --- |
| `ingestion` | Document ingestion, PDF parsing, table extraction, chunking | 3, 7, 11 |
| `normalization` | Data normalisation | 3 |
| `documents` | Stored documents and evidence | 4 |
| `retrieval` | Embeddings, hybrid retrieval | 7, 8 |
| `llm` | OpenAI client, prompts, cost tracking | 6 |
| `workflow` | Agent orchestration | 6, 9 |
| `calculation` | Calculation engine | 5 |
| `verification` | Numerical verification, citations | 10 |
| `reports` | Report generation | 12 |
| `evaluation` | Evaluation | 6, 13 |
| `api`, `core` | User management, settings, logging, errors | 2, 4, 12 |

### Moving to microservices later

Split only when a measurement calls for it. The likely order is PDF parsing first, because it is CPU-heavy and bursty, then batch evaluation. Retrieval and calculation should stay in-process: a network hop would add latency and failure modes with nothing gained. The split stays possible because modules exchange Pydantic types and never read each other's tables.

## 2. Low-level design

### Core types

```mermaid
classDiagram
    class EvidenceUnit {
        id: str
        document_id: str
        kind: text or table_row
        text: str
        cells: list of TableCell
    }
    class TableCell {
        id: str
        row_label: str
        column_label: str
        raw: str
        value: Decimal
        is_percent: bool
        currency: str or null
        unit_multiplier: Decimal or null
    }
    class Operand {
        kind: source, constant or step
        source_id: str or null
        raw: str
    }
    class Step {
        op: Operation
        args: list of Operand
    }
    class Program {
        steps: list of Step
        result_kind: number, ratio or boolean
    }
    class Answer {
        value: Decimal or bool or null
        display: str
        status: answered or abstained
        checks: list of Check
        citations: list of str
        limitations: list of str
    }
    EvidenceUnit "1" *-- "0..*" TableCell
    Program "1" *-- "1..*" Step
    Step "1" *-- "1..2" Operand
    Operand ..> TableCell : cites
    Answer ..> Program : computed by
```

### Identifiers

| Thing | Format | Example |
| --- | --- | --- |
| Document | FinQA `filename` | `ADI/2009/page_49.pdf` |
| Question | `{split}:{FinQA id}`, because test and private test share IDs | `dev:ADI/2009/page_49.pdf-1` |
| Text evidence | `{document}#text_{i}` | `ADI/2009/page_49.pdf#text_1` |
| Table row | `{document}#table_{row}` | `ADI/2009/page_49.pdf#table_1` |
| Table cell | `{document}#table_{row}_c{col}` | `ADI/2009/page_49.pdf#table_1_c2` |

`text_i` counts through `pre_text` followed by `post_text`, and `table_0` is the header row. This is FinQA's own numbering, so retrieval can be scored against `gold_inds` by ID. Cells use positions because 4.5% of pages repeat a row label.

### Repository layout

```text
.claude/skills/          Workflow and domain skills for Claude Code
specs/                   Constitution, roadmap, one folder per phase
docs/                    Decisions, dataset analysis, cost, learning guide
backend/
  app/
    api/                 Routers, request and response models
    core/                Settings, logging, errors, database session
    ingestion/  normalization/  documents/  retrieval/  llm/
    calculation/  verification/  workflow/  evaluation/
    prompts/             Versioned prompt files
  migrations/
  tests/                 unit/  integration/  dataset/
frontend/                Phase 12
evaluation/              Experiment configs and committed result summaries
data/                    Git-ignored: raw/ processed/ cache/
data_engineering/        Phase 14
docker-compose.yml       The local database
infrastructure/          Terraform in Phase 16
notebooks/  scripts/
```

Folders appear when their phase starts. Compared with the brief, `agents`, `tools`, `services` and `repositories` are dropped as top-level folders. Grouping by capability keeps everything about calculation in one place, where grouping by layer would spread it over five.

## 3. Question workflow

The brief lists ten agents. Here most of them are ordinary functions, because a deterministic step is cheaper, faster and testable. The model is called where language understanding is needed.

```mermaid
flowchart TD
    q["Question"] --> scope["Resolve scope: page, company, year"]
    scope --> ret["Retrieve evidence"]
    ret --> plan["Plan: model writes a typed program"]
    plan --> val{"Program valid?"}
    val -- yes --> exe["Execute in Python"]
    val -- no --> budget{"Retry left and within budget?"}
    exe --> ver{"Verified against source?"}
    ver -- yes --> fmt["Format answer, citations and warnings"]
    ver -- no --> budget
    budget -- "yes, with the error" --> plan
    budget -- no --> abs["Abstain and say what is missing"]
    plan -- "evidence insufficient" --> abs
```

| Requested agent | Implementation | Model call? |
| --- | --- | --- |
| Orchestrator | Graph edges and a budget guard | no |
| Query understanding | Part of the planning call. Follow-up questions may need a small call of their own (Phase 12) | no |
| Document retrieval | Search functions | embeddings only |
| Table understanding | Parsed at ingestion; the model sees labelled rows with IDs | no |
| Financial reasoning | The planning call | **yes** |
| Calculator | Calculation engine | no |
| Verification | Checks in code, then at most one re-plan | on retry |
| Insights, Reports | Statistics in code, model writes the wording (Phase 12) | yes |
| Evaluation | Offline pipeline | no |

A standard question costs one call, or two after a retry.

### Sequence for a successful question

```mermaid
sequenceDiagram
    actor U as User
    participant A as API
    participant W as Workflow
    participant R as Retrieval
    participant L as LLM gateway
    participant C as Calculation
    participant V as Verification
    U->>A: POST /api/v1/chat
    A->>W: question and document scope
    W->>R: search
    R-->>W: evidence units with IDs
    W->>L: question and evidence
    L-->>W: typed program
    W->>C: validate and execute
    C-->>W: result and step trace
    W->>V: program, result, evidence
    V-->>W: passed, perhaps with warnings
    W-->>A: answer, citations, trace
    A-->>U: 200 response
```

## 4. Retrieval

There are two tracks, and their results are never combined.

| | Track A: within the page | Track B: across the corpus |
| --- | --- | --- |
| Task | Rank the sentences and rows of the question's page | Find the right page, then the right evidence |
| Why | Official FinQA setting, valid labels | Realistic, and the case where RAG is needed |
| Limit | Pages average 875 tokens, so sending the whole page is a strong baseline | FinQA questions assume a known page and seldom identify the company, so a scope is needed |
| Metrics | Recall@K, Precision@K, MRR on `gold_inds` | Page Recall@K, labelled custom |

```mermaid
flowchart LR
    subgraph Index
        doc["Page"] --> units["Text units and table rows with headers"]
        units --> kw["BM25 index"]
        units --> emb["Embeddings cached by content hash"]
        emb --> vec[("pgvector")]
    end
    subgraph Query
        question["Question"] --> filter["Scope filter"]
        filter --> s1["Keyword search"]
        filter --> s2["Vector search"]
        s1 --> rrf["Reciprocal Rank Fusion"]
        s2 --> rrf
        rrf --> rer["Local reranker, a third vote"]
        rer --> exp["Units, or the whole pages for /chat"]
    end
    kw --> s1
    vec --> s2
```

The ten strategies in the brief are settings of this one pipeline. Naive, semantic, keyword, hybrid, filtered and reranked retrieval switch stages on or off. Parent-child is the last step, where `/chat` reads the whole pages of the best units. Table-aware is the row format. Multi-query and searching again after an abstention are not built. The default is reranked ([decision 20](docs/decisions.md)).

## 5. Numerical reasoning

```mermaid
flowchart LR
    raw["Raw cell: $ -23158 ( 23158 )"] --> val["Value: -23158"]
    val --> op["Operand: source ID"]
    op --> prog["Program: typed steps"]
    prog --> eng["Decimal engine"]
    prog --> off["Official-semantics adapter"]
    eng --> res["Canonical result: 0.30"]
    res --> disp["Display: 30%"]
    off --> bench["Benchmark value: 0.3"]
```

The brief's example, growth from 500 to 650, becomes:

```json
{
  "steps": [
    {"op": "subtract", "args": [{"kind": "source", "source_id": "doc#table_1_c1", "raw": "650"},
                                {"kind": "source", "source_id": "doc#table_1_c2", "raw": "500"}]},
    {"op": "divide",   "args": [{"kind": "step", "raw": "#0"},
                                {"kind": "source", "source_id": "doc#table_1_c2", "raw": "500"}]}
  ],
  "result_kind": "ratio"
}
```

The result is `0.30`, displayed as `30%`. The brief adds a third step, `multiply(#1, 100)`. It is left out because FinQA stores 90.3% of its percent answers as fractions, so that step would make most correct answers score as wrong.

**Two executors, one program.** The product engine uses `Decimal` and checks units and currency. The benchmark adapter reproduces the official script exactly: binary floats, as-printed numbers, rounding to five places, strict equality. Keeping them apart stops benchmark quirks from leaking into the product.

**Checks, in order:** the program matches the schema; every source ID exists and was in the evidence given to the model; units and currency are compatible; the raw value matches the source again; a second calculation gives the same result. If one fails, there is no answer. Then the years, the direction of a change, the size of a share and the kind of result are compared with the question, and a failure is a warning. [How well this works](docs/verification-report.md) is measured with damaged programs. The checks prove the arithmetic and the sourcing. They cannot prove that the model picked the *right* row, which is why the evaluation measures that separately.

## 6. Data

### MVP tables

```mermaid
erDiagram
    DOCUMENT ||--o{ EVIDENCE_UNIT : contains
    EVIDENCE_UNIT ||--o{ TABLE_CELL : has
    EMBEDDING ||--o{ EVIDENCE_UNIT : "found by content hash"
    RUN ||--o{ QUERY : groups
    QUERY ||--o{ RETRIEVED_EVIDENCE : found
    EVIDENCE_UNIT ||--o{ RETRIEVED_EVIDENCE : "appears in"
    QUERY ||--o{ LLM_CALL : made
    PROMPT_VERSION ||--o{ LLM_CALL : used
    QUERY ||--o| EVAL_RESULT : "scored as"
    EVAL_LABEL ||--o{ EVAL_RESULT : "scored against"
```

| Table | Main columns | Indexes |
| --- | --- | --- |
| `document` | id, source, ticker, fiscal_year, page | (ticker, fiscal_year) |
| `evidence_unit` | id, document_id, position, kind, text, search_text, content_hash | unique (document_id, position) |
| `table_cell` | id, evidence_unit_id, position, row_label, column_label, raw, value, is_percent, currency, unit_multiplier, unit_source, no_value_reason | unique (evidence_unit_id, position) |
| `embedding` | content_hash, model, vector | primary key (content_hash, model); searched exactly, see [decision 19](docs/decisions.md) |
| `run` | id, config, git_commit, dataset_checksum, started_at | (started_at) |
| `query` | id, run_id, question, document_id, status, answer, latency_ms, cost_usd, created_at | (run_id, status) |
| `llm_call` | id, query_id, model, prompt_version, outcome, attempts, from_cache, token counts, cost_usd, latency_ms, error, response, created_at | (query_id) |
| `eval.question` | key, split, document_id, question | separate schema |
| `eval.label` | question_key, program, exe_ans, gold_inds, answer; no test labels before the final run | separate schema |
| `eval.result` | query_id, question_key, prediction, category | (category) |

Each table is created in the phase that first fills it. The answer with its steps, citations and checks is JSON in `query` ([decision 22](docs/decisions.md)). The application connects with a role that reads documents, adds rows to `query` and `llm_call`, and has no rights on the `eval` schema. An accidental join to the labels fails with a permission error.

**Later tables:** company, page and section (Phase 11); user, organisation, project, conversation, message, report, feedback and audit log (Phase 12). They are left out now because unused tables still have to be migrated and maintained.

### Data flow

```mermaid
flowchart LR
    src["FinQA JSON at a pinned commit"] --> chk["Checksum and schema check"]
    chk --> split{"Allowlisted field?"}
    split -- yes --> inf["Inference records"]
    split -- no --> lab["Labels"]
    inf --> parse["Parse numbers, units, signs"]
    parse --> pq["JSON Lines, then PostgreSQL"]
    lab --> es[("eval schema")]
    pq --> run["Workflow run"]
    run --> pred["Predictions"]
    pred --> score["Scoring"]
    es --> score
    score --> rep["Results report"]
```

## 7. API contracts

All routes sit under `/api/v1`. Errors have the form `{"error": {"code", "message", "request_id"}}`.

| Method and path | Purpose | Phase |
| --- | --- | --- |
| `GET /health` | Service and database status | 2 |
| `GET /documents`, `GET /documents/{id}` | List and read documents | 4 |
| `POST /calculate` | Run a typed program or named formula | 5 |
| `POST /chat` | Answer a question | 6 |
| `POST /search` | Return ranked evidence | 7 |
| `POST /verify` | Check a program against its sources | 10 |
| `POST /evaluations/run`, `GET /evaluations/results` | Start and read experiments | 13 |
| `POST /documents/upload`, `POST /documents/{id}/process`, `DELETE /documents/{id}` | Manage uploads | 11 |
| `GET /companies`, `/companies/{id}`, `/companies/{id}/financials` | Company data | 11 |
| `POST /compare`, `/chat/stream`, `/reports/generate`, `/feedback`; `GET /conversations`, `/reports/{id}`, `/analytics` | Dashboard features | 12 |

`POST /chat` example:

```json
{"question": "What was the growth in revenue from 2022 to 2023?",
 "document_ids": ["EXMP/2023/page_10.pdf"]}
```

```json
{"query_id": "...", "status": "answered", "answer": "30%", "reason": null,
 "calculation": {
   "value": "0.3", "result_kind": "ratio", "display": "30%", "formula": "(650 - 500) / 500",
   "steps": [{"op": "subtract", "value": "150", "unit_multiplier": "1000000"}, "..."],
   "citations": [
     {"source_id": "EXMP/2023/page_10.pdf#table_1_c1", "label": "revenue, 2023", "raw": "$ 650"},
     {"source_id": "EXMP/2023/page_10.pdf#table_1_c2", "label": "revenue, 2022", "raw": "$ 500"}]},
 "checks": [{"name": "years", "passed": true, "detail": ""}, "..."],
 "limitations": ["Whether these are the right numbers for the question has not been verified."],
 "cost_usd": "0.0004"}
```

Decimals travel as strings so that no client rounds them silently. The numbers above are illustrative, and some fields are left out. An abstention has a `reason` instead of a calculation. `document_ids` holds one ID, or none to search for the best three pages.

## 8. Security

| Threat | Control |
| --- | --- |
| Instructions hidden in a document | Document text is delimited as data, tools are read-only, and output must fit a typed schema |
| Model output used as code | There is no code path that executes it |
| Reading another user's documents | Ownership filter in every query and row-level security (Phase 12) |
| Malicious upload | Checks on type, size and page count; parsing in an isolated worker (Phase 11) |
| Runaway spending | Cost cap per question and per run |
| Leaked secrets | Environment variables, log redaction, secret scan in CI |

## 9. Cloud deployment (Phase 16)

```mermaid
flowchart LR
    user["Browser"] --> cdn["CloudFront"]
    cdn --> web["Frontend"]
    cdn --> lb["Load balancer"]
    lb --> api["API on ECS Fargate"]
    api --> pg[("RDS PostgreSQL with pgvector")]
    api --> redis[("ElastiCache")]
    api --> queue["SQS"]
    queue --> worker["Worker on ECS Fargate"]
    worker --> s3[("S3 documents")]
    worker --> pg
    api --> sm["Secrets Manager"]
    api --> oai["OpenAI API"]
    worker --> oai
```

This is a direction and not a commitment. A single small server would be enough for a portfolio demo, so Phase 16 starts with a cost comparison.
