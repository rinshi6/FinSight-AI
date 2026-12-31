# Plan: Phase 2

**Status:** Approved, 31 December 2026 · **Spec:** [spec.md](spec.md)

## Concepts first

**Lock file.** `pyproject.toml` says what we want ("FastAPI"). `uv.lock` records exactly what we got, down to each indirect dependency. Installing from the lock gives you, CI and a stranger the same versions.

**Settings from the environment.** The same code runs on your laptop, in CI and in the cloud. Only the environment differs, so passwords and ports live there and not in the code. A bad setting should stop the program at startup, when it is easy to see, and not at the first request.

**Health check.** An endpoint that answers "can this service do its job now?" It has to fail fast. A health check that hangs is worse than one that says no.

**Request ID.** A random label given to each request and written on every log line it causes. When a user reports a problem, the ID finds the exact lines.

## Approach

A small FastAPI app with three parts: settings, database connection and logging. It has one endpoint, which asks PostgreSQL whether it is alive and whether pgvector is available.

```mermaid
flowchart LR
    req["Request"] --> mid["Request ID middleware"]
    mid --> health["GET /api/v1/health"]
    health --> db{"Database answers in 2 s?"}
    db -- yes --> ok["200 with status"]
    db -- no --> down["503, names the failing part"]
    env[".env or environment"] --> set["Settings, checked at startup"]
    set --> health
```

### Traps found before writing code

I tested the riskiest assumptions in a throwaway project on Windows 11.

| Trap | What I saw | What the plan does |
| --- | --- | --- |
| `localhost` doubles the timeout | A silent server took 4.0 s through `localhost` and 2.0 s through `127.0.0.1`, because IPv6 and IPv4 are tried in turn | Default to `127.0.0.1` with a 2 s timeout, inside the 3 s limit |
| Validation errors print the bad value | A password typed into the port setting appeared in the error | Set `hide_input_in_errors=True` |
| Crashes lose the request ID | With middleware alone, a 500 response had no ID | An exception handler adds it |
| A reused connection has no time limit | A database that froze after a good check hung the next one | The health check opens a new connection each time |
| PostgreSQL 18 images moved their data folder | The image's volume is `/var/lib/postgresql`, not the older `/var/lib/postgresql/data` | Mount the volume at the new path |

## Files

| Path | Purpose |
| --- | --- |
| `pyproject.toml`, `uv.lock`, `.python-version` | Dependencies and tool settings, Python 3.12 |
| `docker-compose.yml` | PostgreSQL 18 with pgvector, named project and volume, bound to `127.0.0.1` |
| `.env.example`, `.gitignore`, `.gitattributes` | Settings template, ignored files, consistent line endings |
| `LICENSE` | MIT |
| `backend/app/main.py` | Builds the app |
| `backend/app/core/settings.py` | Typed settings |
| `backend/app/core/logging.py` | JSON logs with the request ID |
| `backend/app/core/middleware.py` | Request ID on every response |
| `backend/app/core/database.py` | Engine and health query |
| `backend/app/api/health.py` | The endpoint |
| `backend/tests/unit/`, `backend/tests/integration/` | Tests |
| `scripts/check.py` | Runs lint, format check, types and tests |
| `.github/workflows/ci.yml` | The same checks, plus a secret scan |
| `README.md` | Setup for PowerShell and WSL2 |

`pyproject.toml` sits at the root so that scripts, notebooks and the backend share one environment.

## Interfaces

| Setting | Default | Required |
| --- | --- | --- |
| `DB_HOST` | `127.0.0.1` | |
| `DB_PORT` | `5434` | |
| `DB_NAME`, `DB_USER` | `finsight` | |
| `DB_PASSWORD` | | yes |
| `OPENAI_API_KEY` | empty | |
| `LOG_LEVEL` | `INFO` | |

Docker Compose reads the same `.env`, so each value is written once.

`GET /api/v1/health`:

```json
{"status": "ok", "checks": {"database": "ok", "pgvector": "ok"}}
```

When the database is down, the response is 503 with `"status": "unavailable"`, `"database": "unavailable"` and `"pgvector": "unknown"`.

## Alternatives rejected

| Option | Why not |
| --- | --- |
| Async database access | On Windows, async psycopg does not run on the default event loop. FastAPI runs ordinary functions in threads, which is enough here. OpenAI calls will be async in Phase 6, where waiting dominates |
| API in Docker during development | Slower reloads and harder debugging, with no benefit yet |
| Makefile | Not available in PowerShell by default; `scripts/check.py` works everywhere |
| Our own network block for tests | `pytest-socket` already does it |
| Using a PostgreSQL already installed on the machine | Would mix this project with your other databases |

## Dependencies

All install together on Python 3.12, tested on Windows.

| Package | Version | Why | Licence |
| --- | --- | --- | --- |
| fastapi | 0.170.8 | API | MIT |
| uvicorn | 0.58.0 | Runs the API | BSD-3-Clause |
| pydantic-settings | 2.16.4 | Typed settings | MIT |
| sqlalchemy | 2.1.10 | Database access | MIT |
| psycopg | 3.3.11 | PostgreSQL driver | LGPL-3.0, fine as an unmodified dependency |
| structlog | 26.1.0 | JSON logs | MIT or Apache-2.0 |
| pytest, pytest-cov | 9.2.0, 7.1.0 | Tests | MIT |
| pytest-socket | 0.8.1 | Blocks outside network in tests | MIT |
| httpx2 | 2.18.4 | FastAPI's test client, which has deprecated `httpx` | BSD-3-Clause and MIT |
| ruff, mypy | 0.17.8, 2.5.0 | Lint and types | MIT |

The `openai` package is not installed until Phase 6.

## Test strategy

| Criterion | Proof |
| --- | --- |
| AC-1, AC-2 | Follow the README in a new folder, once in PowerShell and once in WSL2. In WSL2 the clone goes in the Linux file system, because a Windows `.venv` cannot be shared |
| AC-3 | Integration test: create the extension inside a transaction, roll back, then call the endpoint |
| AC-4 | CI step: write a row, `docker compose down`, `up`, read it back. The volume is kept |
| AC-5 | Integration test against a closed port and against a server that accepts but never answers. This needs no container to be stopped |
| AC-6 | Unit tests; one compares `.env.example` with the settings class |
| AC-7 | Unit test with a fake key, covering printed settings, logs and a validation error |
| AC-8 | Unit test: a request to `api.openai.com` raises the block error |
| AC-9 | A green run on GitHub |
| AC-10 | Search: no `openai` import in the code |

**One change from the spec:** AC-4 becomes a CI step in place of an integration test. A test suite that restarts its own database is fragile, and it could not control the WSL2 engine from Windows.

Unit tests run without Docker. If the database is not running, integration tests fail with a clear message. They do not skip silently.

## API cost

None.

## Constitution check

- **Rule 13, runs locally:** proven by AC-1 and AC-2.
- **Rule 14, dependencies:** listed above with licences.
- **Rule 17, secrets:** the key and password use a secret type, errors hide input, and CI scans for leaks. `gitleaks-action` needs no licence key for a personal GitHub account.
