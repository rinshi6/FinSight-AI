# FinSight AI

Ask a question about a financial report and get an answer you can check. Every figure links to its source cell or to the calculation that produced it.

A language model chooses the numbers and the operations. Python does the arithmetic, verifies the result against the source, and declines to answer when a number cannot be traced.

> **Status:** early development. It answers a question from a page that you name, or searches 2,789 pages for it, and shows its calculation and sources. It checks the sources and the arithmetic twice, and warns if an answer does not seem to fit the question. With the right page given, it answers 67.2% of 883 FinQA dev questions correctly by our own metric ([stored run](evaluation/results/graph.v3-gpt-6-luna-low-883.json)). The model alone, without our calculator, reaches 69.7% ([stored run](evaluation/results/baseline_answer.v1-gpt-6-luna-low-883.json)), but shows no checkable calculation. When our system also has to find the page, it answers 42.0% of 1,147 test questions correctly. The [evaluation report](docs/evaluation-report.md) shows why, and where it fails. See [progress](PROJECT_PROGRESS.md).

## Set up

You need Git, [uv](https://docs.astral.sh/uv/) and Docker. You do not need Python, because uv installs the right version. An OpenAI key is only needed for asking questions, and that is the only part that costs money.

Docker can be [Docker Desktop](https://docs.docker.com/desktop/) or [Docker Engine](https://docs.docker.com/engine/install/ubuntu/) inside WSL2. Use one, not both, because they would compete for the same port.

### Windows (PowerShell)

1. Install uv, then open a new terminal:

   ```powershell
   winget install --id astral-sh.uv -e
   ```

2. Get the code and install the locked dependencies:

   ```powershell
   git clone https://github.com/rinshi6/FinSight-AI.git
   cd FinSight-AI
   uv sync --locked
   ```

3. Create your settings file. In Notepad, set `DB_PASSWORD` and `DB_APP_PASSWORD` to two different passwords of letters and digits, then save:

   ```powershell
   Copy-Item .env.example .env
   notepad .env
   ```

4. Start the database, create its tables, download the dataset (109 MB), load it and run every check:

   ```powershell
   docker compose up -d --wait
   uv run python scripts/database.py upgrade
   uv run python scripts/dataset.py
   uv run python scripts/database.py load
   uv run python scripts/check.py
   ```

   If Docker runs inside WSL2, put `wsl` in front of each `docker` command: `wsl docker compose up -d --wait`.

### WSL2 or Linux

Clone into the Linux file system, such as your home folder, and not under `/mnt/c`. A Windows copy of the project cannot be shared, because its `.venv` holds Windows programs.

1. Install uv:

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   source ~/.local/bin/env
   ```

2. Get the code and install the locked dependencies:

   ```bash
   cd ~
   git clone https://github.com/rinshi6/FinSight-AI.git
   cd FinSight-AI
   uv sync --locked
   ```

3. Create your settings file, and set `DB_PASSWORD` and `DB_APP_PASSWORD` to two different passwords of letters and digits:

   ```bash
   cp .env.example .env
   nano .env
   ```

4. Start the database, create its tables, download the dataset (109 MB), load it and run every check:

   ```bash
   docker compose up -d --wait
   uv run python scripts/database.py upgrade
   uv run python scripts/dataset.py
   uv run python scripts/database.py load
   uv run python scripts/check.py
   ```

Setup worked if the last line is `All checks passed.`

### Run the service

```
uv run --directory backend python -m app.main
```

Open <http://127.0.0.1:8000/api/v1/health>. You should see:

```json
{"status":"ok","checks":{"database":"ok","pgvector":"ok"}}
```

Then try the documents. Each value comes with the cell it was read from:

- <http://127.0.0.1:8000/api/v1/documents?ticker=ADI> lists the pages of one company.
- <http://127.0.0.1:8000/api/v1/documents/ADI/2009/page_49.pdf> shows one page.
- <http://127.0.0.1:8000/docs> describes every endpoint and lets you try it.

To try a calculation, open `POST /api/v1/calculate` on that page, choose "Try it out" and send this body. It asks for the growth in revenue from 2001 to 2002, by the IDs of two table cells. The answer is `43.5%`, with the formula, each step and both cells:

```json
{
  "formula": {
    "name": "growth",
    "inputs": {
      "start": {"kind": "source", "source_id": "CNC/2003/page_41.pdf#table_1_c2", "raw": "395155"},
      "end": {"kind": "source", "source_id": "CNC/2003/page_41.pdf#table_1_c1", "raw": "567048"}
    }
  }
}
```

### Search

Open `POST /api/v1/search` on the same page and send this body. It finds the evidence that shares words with the question, costs nothing and needs no key:

```json
{
  "question": "How did revenue change from 2001 to 2002?",
  "method": "keyword",
  "document_id": "CNC/2003/page_41.pdf"
}
```

Leave out `document_id` to search all 2,789 pages, or use `ticker` and `fiscal_year` to limit the search.

Without `method`, the search also finds similar meanings, and a small model on your computer reorders the best results. That needs an OpenAI key, as described below, an index, which you build once for about $0.05, and a free download of 91 MB:

```
uv run python scripts/embed.py
uv run python scripts/download_reranker.py
```

### Ask a question

This needs an [OpenAI API key](https://platform.openai.com/api-keys) and costs a small fraction of a cent for each question. A question that could cost more than `QUESTION_BUDGET_USD`, one cent, is not asked.

1. Set `OPENAI_API_KEY` in `.env`, then stop the service and start it again.
2. On <http://127.0.0.1:8000/docs>, open `POST /api/v1/chat`, choose "Try it out" and send:

   ```json
   {
     "question": "By what percentage did revenue grow from 2001 to 2002?",
     "document_ids": ["CNC/2003/page_41.pdf"]
   }
   ```

Leave out `document_ids` to let the system search for the page, after the two commands above. `ticker` and `fiscal_year` can limit that search.

The model only chooses the numbers and the operations. The calculation engine produces the answer, and `citations` shows the cells it used. If the page lacks a number, the status is `abstained`, with a reason. The same question asked twice is answered from `data/cache/` at no cost.

`checks` lists what was checked. A failed check is a warning, and its `detail` says why, for example because the question names a year that was not used. Passing all of them does not prove that the right line was chosen ([how well the checks work](docs/verification-report.md)).

### Check a number from a report

`POST /api/v1/verify` needs no key. Send a program, and the number that the report claims:

```json
{
  "program": {
    "steps": [
      {"op": "subtract", "args": [
        {"kind": "source", "source_id": "CNC/2003/page_41.pdf#table_1_c1", "raw": "567048"},
        {"kind": "source", "source_id": "CNC/2003/page_41.pdf#table_1_c2", "raw": "395155"}]},
      {"op": "divide", "args": [
        {"kind": "step", "raw": "#0"},
        {"kind": "source", "source_id": "CNC/2003/page_41.pdf#table_1_c2", "raw": "395155"}]}
    ],
    "result_kind": "ratio"
  },
  "claimed": "45%"
}
```

The reply has `"passed": false` and explains: `The sources give 43.5% and not 45%.`

Press Ctrl+C to stop the service. `docker compose down` stops the database and keeps its data.

### Run the experiments

`uv run python scripts/evaluate.py --system graph --questions 10` asks our system ten FinQA questions, scores the answers and costs about $0.003. `--system baseline` lets the model calculate by itself, `plain` leaves out the second plan, `search` has to find the page first, and `missing` takes the evidence away to see if the system admits it. `--help` lists the systems between `baseline` and `search`, where each changes one thing. Use `100` or `883` for more, and add `--tier flex` for half the price. The command prints the expected price first and stops if it is above $0.25. `--estimate-only` shows the price without asking anything.

`uv run python scripts/failures.py` sorts every wrong answer of the chosen system by cause, for free. The list, with notes on 60 that were read one by one, is in [evaluation/failures](evaluation/failures/).

`uv run python scripts/evaluate_retrieval.py` measures all four kinds of search on the 883 dev questions for less than $0.001. It takes about 20 minutes.

### Update an older copy

Your database and settings are kept. The commands work in PowerShell and WSL2.

1. Get the new version:

   ```
   git pull
   uv sync --locked
   ```

2. Only if your `.env` has no `DB_APP_PASSWORD`, add a random one:

   ```
   uv run python -c "import secrets; open('.env', 'a').write('\nDB_APP_PASSWORD=' + secrets.token_hex(16) + '\n')"
   ```

3. Start the database as in step 4 above, then update its tables and reload the data:

   ```
   uv run python scripts/database.py upgrade
   uv run python scripts/dataset.py
   uv run python scripts/database.py load
   ```

### If something goes wrong

| Message | Fix |
| --- | --- |
| `Set DB_PASSWORD in .env` or `DB_PASSWORD: Field required` | Step 3 was skipped, or the file was not saved |
| `DB_APP_PASSWORD: Field required` | Your `.env` is older than this setting. See [Update an older copy](#update-an-older-copy) |
| `password authentication failed for user "finsight"` | PostgreSQL keeps the password from its first start. Put the old one back in `.env` |
| `password authentication failed for user "finsight_app"` | Run `uv run python scripts/database.py upgrade`. It creates the login, or gives it the password from `.env` |
| `No usable database at 127.0.0.1:5434` | If it does not mention the password, start the database with step 4 |
| `FinQA is not in data/raw`, or `pages.jsonl is missing` | Download it with `uv run python scripts/dataset.py` |
| `index_not_ready` | Run `uv run python scripts/database.py load`, and for meaning search `uv run python scripts/embed.py` |
| The database stops by itself in WSL2 | Ubuntu shuts down when nothing uses it. Keep an Ubuntu window open, and run `docker compose up -d --wait` again |
| `reranker_not_ready` | Run `uv run python scripts/download_reranker.py` |
| `model_not_configured` | Set `OPENAI_API_KEY` in `.env` and start the service again |
| `model_unavailable` | OpenAI did not answer. The log line `model_call` shows the reason, such as `insufficient_quota` for an account without credit |
| `budget_exceeded` | The page is long, or `LLM_MAX_OUTPUT_TOKENS` is high. Raise `QUESTION_BUDGET_USD` if you accept the price |
| An empty list of documents | Load them with `uv run python scripts/database.py load` |
| `The database is not available` | Start the database with step 4. If it is running, run `uv run python scripts/database.py upgrade` |
| `port is already allocated` or `address already in use` | Another program uses port 5434. Set a free one as `DB_PORT` in `.env` |
| `failed to connect to the docker API` | Docker is not running. Start Docker Desktop, or use the `wsl` prefix |

To run only the tests that need no database and no dataset, use `uv run pytest backend/tests/unit`.

## Where to look

| Document | Contents |
| --- | --- |
| [Platform spec](specs/00-platform/spec.md) | Problem, requirements, MVP scope, risks |
| [Architecture](ARCHITECTURE.md) | Diagrams, data model, API contracts |
| [Decisions](docs/decisions.md) | What was chosen, what was rejected, and why |
| [Dataset analysis](docs/dataset-analysis.md) | What FinQA really contains, including its traps |
| [Notebook](notebooks/finqa_eda.ipynb) | The same data in charts |
| [Roadmap](specs/roadmap.md) | Phases and acceptance criteria |
| [API cost](docs/api-cost.md) | Price assumptions and budget |
| [Learning guide](docs/learning-guide.md) | Concepts, exercises, interview questions |
| [Progress](PROJECT_PROGRESS.md) | Current state |

## How it is built

The project uses spec-driven development with [Claude Code](https://code.claude.com/docs/en/skills) skills, stored in `.claude/skills/`. Each phase is specified, planned and approved before any code is written, then checked against its acceptance criteria.

| Skill | Purpose |
| --- | --- |
| `/sdd-specify N` | Write the spec for phase N |
| `/sdd-plan N` | Design the approach |
| `/sdd-tasks N` | Split it into tasks |
| `/sdd-implement` | Build the next task, test first |
| `/sdd-verify N` | Prove the acceptance criteria |
| `/teach-module` | Explain a module and practise it |

Four more skills load by themselves when relevant: `finqa-dataset`, `calculation-engine`, `openai-api` and `evaluation-protocol`.

## Data

[FinQA](https://github.com/czyssrs/FinQA) by Chen et al., EMNLP 2021, MIT licence. The data is downloaded and not stored in this repository.

This project is for research and education. It does not give investment advice.
