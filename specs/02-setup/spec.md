# Phase 2: Environment and repository

**Status:** Approved, 31 December 2026 · **Requirements covered:** NFR-07, NFR-08, NFR-10, and the health endpoint of FR-11

## Goal

Anyone can clone the repository, run a few commands, and have a tested service talking to a database. Every later phase builds on this, so problems with versions, ports and settings are solved once, here.

This phase costs nothing to run and needs no OpenAI key.

## Verified facts

Checked on 31 December 2026 on Windows 11 with WSL2, or at the official source.

| Fact | Consequence |
| --- | --- |
| The system Python is often not 3.12 | `uv` selects the version |
| Ports 5432 and 5433 are commonly in use by other PostgreSQL installations | Default to 5434 |
| Docker can run in Docker Desktop or directly in WSL2 | Support both |
| Project paths can contain spaces | Quote paths and test with one |
| `pgvector/pgvector:1.0.0-pg18` exists on Docker Hub | Use a pinned tag |
| Current actions: `checkout` v7.0.1, `setup-uv` v10.4.2, `gitleaks-action` v3.0.0 | Pin these in CI |

## Behaviour

1. One command installs the exact locked dependencies with Python 3.12, whichever Python is the system default.
2. `docker compose up` starts PostgreSQL 18 with pgvector on port 5434. Its data survives a restart.
3. The project has its own Compose project name, container and volume. It never touches other databases on the machine.
4. `GET /api/v1/health` returns 200 with service and database status when both work.
5. When the database is unreachable, the same endpoint returns 503 within 3 seconds and names the failing part. It exposes no password, host or stack trace.
6. Settings come from environment variables or a local `.env`. If a required one is missing or invalid, startup stops with a message naming it and never printing its value.
7. The OpenAI key is optional in this phase. If it is set, it is held as a secret type that prints as `**********`.
8. Each response carries a request ID, which also appears in the structured log line for that request.
9. Tests cannot reach the OpenAI API. An attempt fails the test.
10. One command runs lint, format check, type check and tests. CI runs the same checks.
11. Git ignores `.env`, `data/`, caches and virtual environments.

## Acceptance criteria

| ID | Criterion | Proof |
| --- | --- | --- |
| AC-1 | A fresh clone reaches passing tests using only the README, in PowerShell | Run in a new temporary folder whose path contains a space |
| AC-2 | The same works in WSL2 | Run in a new folder inside WSL2 |
| AC-3 | Compose starts PostgreSQL with pgvector, and health reports it | Integration test runs `CREATE EXTENSION vector` and calls the endpoint |
| AC-4 | Data survives removing and recreating the container | CI step, see the [plan](plan.md#test-strategy) |
| AC-5 | A stopped database gives 503 within 3 seconds with no sensitive detail | Integration test |
| AC-6 | A missing setting stops startup and is named; `.env.example` lists every setting | Unit tests, one of which compares the file with the settings class |
| AC-7 | The key never appears in logs, errors or printed settings | Unit test with a fake key |
| AC-8 | Tests cannot call OpenAI | Unit test that tries and expects to be blocked |
| AC-9 | Lint, types, tests and a secret scan pass in CI on push | Link to a green run |
| AC-10 | Total API spend is $0 | No OpenAI call exists in the code |

## Out of scope

- Database tables and migrations (Phase 4)
- OpenAI calls (Phase 6)
- Redis, which waits until something needs it
- Authentication, frontend and deployment

## Choices made

- **PostgreSQL 18 image**, the current major version with a pgvector build.
- **Port 5434 by default**, changeable in `.env`.
- **The API runs directly on the machine during development**, and only the database runs in Docker. Code reloads faster and debugging is simpler. An API image comes in Phase 16.
- **Either Docker works:** Docker Desktop from PowerShell, or an engine running in WSL2. The README covers both, but use only one at a time, because both would claim port 5434.
- **Integration tests need Docker; unit tests do not.** You can work without Docker running.

## Owner decisions

1. **GitHub:** the owner will create an empty public repository. It is needed only for AC-9.
