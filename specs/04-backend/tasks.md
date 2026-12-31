# Tasks: Phase 4

**Plan:** [plan.md](plan.md)

Each task is small enough to review in one sitting and leaves the project working. The logins and permissions come first, because the rest is only safe if they hold.

- [x] **T1: Two logins** (start of AC-2)
  - Files: `backend/app/core/settings.py`, `backend/app/core/database.py`, `backend/app/main.py`, `scripts/database.py`, `.env.example`, `ci.yml`, `README.md`, `backend/tests/conftest.py`, `backend/tests/unit/test_settings.py`, `backend/tests/integration/`
  - Test written first: the API's settings do not contain the owner's password, and a misspelled name in `.env` is still reported
  - Done when: `upgrade` creates `finsight_app`, running it again or six times at once does no harm, the API and its health check use that login, and the password appears in no server log
  - Needs from the owner: the new line in `.env`
- [ ] **T2: Tables and the first migration** (AC-1)
  - Files: `pyproject.toml`, `uv.lock`, `backend/app/documents/tables.py`, `backend/app/evaluation/tables.py`, `backend/migrations/`, `scripts/database.py`, `backend/tests/conftest.py`, `backend/tests/integration/test_migrations.py`
  - Test written first: a temporary database goes up, down to empty, and up again
  - Done when: Alembic finds no difference between code and database, the test shows that it would notice one in either schema, and `rollback` refuses to run without `--delete-all-data`. The project's own database is **not** changed yet
- [ ] **T3: Permissions** (rest of AC-2, start of AC-8)
  - Files: `backend/migrations/versions/`, `backend/tests/integration/test_permissions.py`
  - Test written first: the owner reads a row from every table in `eval`, and `finsight_app` is refused each one
  - Done when: writing and creating anything is refused, temporary tables included; `public` holds only the columns on the allowlist; and the project's own database has the new structure
- [ ] **T4: Save and read documents** (AC-6)
  - Files: `backend/app/documents/store.py`, `backend/tests/integration/test_document_store.py`, `backend/tests/dataset/test_loaded_data.py`
  - Test written first: one invented page comes back equal, with a missing value, a percentage and a scale with its source
  - Done when: all 2,789 real pages come back equal to the evidence built from the files
- [ ] **T5: Questions, labels and the load command** (AC-5, AC-7)
  - Files: `backend/app/evaluation/store.py`, `scripts/database.py`, `README.md`, `backend/tests/integration/test_load.py`, `backend/tests/dataset/test_loaded_data.py`
  - Test written first: a load whose last record is broken leaves the earlier rows untouched
  - Done when: the counts in the spec are met, a second load gives identical rows, a test label is refused, and missing files or tables are named together with the command that fixes them
- [ ] **T6: One error format** (start of AC-4)
  - Files: `backend/app/core/errors.py`, `backend/app/core/middleware.py`, `backend/app/main.py`, `backend/tests/unit/test_errors.py`
  - Test written first: an unknown address answers 404 in the shared format, with the request ID from the header
  - Done when: 404, 405, 422, 500 and 503 share the format, 422 names the parameter without repeating its value, and the health check keeps its own form
- [ ] **T7: Document endpoints** (AC-3, AC-9, rest of AC-4 and AC-8)
  - Files: `backend/app/api/documents.py`, `backend/app/documents/store.py`, `backend/app/main.py`, `backend/tests/integration/test_documents_api.py`
  - Test written first: walking through the list gives every document exactly once
  - Done when: filters and limits behave as specified, odd requests give 422 and not 500, values travel as text, no unexpected field is returned, and an unreachable database gives 503 within 3 seconds
- [ ] **T8: Fresh setup and upgrade** (AC-10)
  - Files: `README.md`
  - Test written first: none; the proof is following the README
  - Done when: a new folder works in PowerShell and in WSL2, and a database volume created by Phase 2 gets the new structure and data without being recreated

## Your assignment

- [ ] **A3: Which companies have the most unreadable tables?** After T5, write one SQL query. For each ticker, show its number of table cells, how many have no value, and that share as a fraction. List the ten highest shares among tickers with at least 500 cells. Then use `no_value_reason` to explain in two or three sentences what most of the missing values are.
  - Hint: join `table_cell` to `evidence_unit` to `document`, and look up `count(*) FILTER (WHERE ...)`. To open a prompt, run `docker compose exec db psql -U finsight`, with `wsl` in front if Docker runs there.
  - Check: without the limits of ten rows and 500 cells, your two counts add up to 67,258 and 24,636.

A1 from [Phase 2](../02-setup/tasks.md) and A2 from [Phase 3](../03-dataset/tasks.md) are still open. None of them blocks the phase.

## Suggested commits

1. `docs: break Phase 4 into tasks` covers this file
2. `feat(core): give the API its own database login` covers T1
3. `feat(database): add tables and first migration` covers T2
4. `feat(database): restrict what the API can read` covers T3
5. `feat(documents): save and read evidence` covers T4
6. `feat(database): add load command` covers T5
7. `feat(api): use one error format` covers T6
8. `feat(api): add document endpoints` covers T7
9. `docs: check fresh setup and upgrade` covers T8
