# Tasks: Phase 2

**Plan:** [plan.md](plan.md)

Each task is small enough to review in one sitting and leaves the project working.

- [x] **T1: Locked environment and one check command** (AC-8, start of AC-1)
  - Files: `pyproject.toml`, `uv.lock`, `.python-version`, `.gitignore`, `.gitattributes`, `LICENSE`, `scripts/check.py`, `backend/tests/unit/test_network_guard.py`
  - Test written first: a request to `api.openai.com` is blocked
  - Done when: `uv run python scripts/check.py` passes on Python 3.12
- [x] **T2: Settings** (AC-6, AC-7)
  - Files: `backend/app/core/settings.py`, `.env.example`
  - Test written first: a missing password is named, and a bad value is never printed
  - Done when: `.env.example` and the settings class are proven to match
- [x] **T3: Logs and request IDs** (AC-7, behaviour 8)
  - Files: `backend/app/core/logging.py`, `backend/app/core/middleware.py`, `backend/app/main.py`
  - Test written first: a crashing route still returns a request ID, and its log line carries the same one
  - Done when: normal, 404 and 500 responses all have an ID
- [x] **T4: Database container** (AC-3, start of AC-4)
  - Files: `docker-compose.yml`, `backend/app/core/database.py`, `backend/tests/integration/`
  - Test written first: pgvector can be created
  - Done when: the container runs on 5434 beside your existing databases
- [x] **T5: Health endpoint** (AC-3, AC-5)
  - Files: `backend/app/api/health.py`
  - Test written first: a silent server gives 503 within 3 seconds
  - Done when: both failure cases and the healthy case pass
- [x] **T6: README setup and fresh-clone check** (AC-1, AC-2, AC-10)
  - Files: `README.md`
  - Test written first: none; the proof is following the README exactly
  - Done when: a new folder reaches passing tests in PowerShell and in WSL2
- [x] **T7: CI** (AC-4, AC-9)
  - Files: `.github/workflows/ci.yml`
  - Test written first: none; the proof is a green run
  - Done when: checks, integration tests, the persistence step and the secret scan pass on GitHub
  - Evidence: [green run](https://github.com/rinshi6/FinSight-AI/actions/runs/52923532434) on commit `716c4c6`

## Your assignment

- [ ] **A1: Reject a bad log level.** After T2, make `LOG_LEVEL=LOUD` stop the program with a message listing the allowed values.
  - Hint: look up `Literal` in Python's `typing` module. No `if` statement is needed.
  - Check: write a test that fails before your change and passes after it.

## Suggested commits

1. `docs: add platform specs, architecture and Claude Code skills` covers Phase 1
2. `build: add locked Python 3.12 environment and checks` covers T1
3. `feat(core): add validated settings` covers T2
4. `feat(core): add structured logs and request IDs` covers T3
5. `feat(db): add PostgreSQL with pgvector` covers T4
6. `feat(api): add health endpoint` covers T5
7. `docs: add setup guide` covers T6
8. `ci: run checks and secret scan` covers T7
