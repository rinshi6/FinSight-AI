# Phase 2 verification

Checked on 31 December 2026 at commit `3dbf8cf`, on Windows 11 with Docker Engine in WSL2, and in [CI](https://github.com/rinshi6/FinSight-AI/actions/runs/52923711262).

| ID | Proof | Observed | Result |
| --- | --- | --- | --- |
| AC-1 | Cloned from GitHub in PowerShell into a new folder with a space in its path, then followed the README | 28 tests and all checks pass on Python 3.12.14; the system default is 3.11 | Pass |
| AC-2 | The same in WSL2, with an empty home folder and no `uv` | 28 tests and all checks pass on Python 3.12.3 | Pass |
| AC-3 | `test_pgvector_can_be_created_and_used`, `test_healthy_database_gives_200` | The extension is created and computes a distance; health returns 200 | Pass |
| AC-4 | CI step "Data survives a new container" | A row is read back from a different container | Pass |
| AC-5 | `test_health.py`: closed port, silent server, database that freezes later | 503 in 2.0 to 2.1 s; the body holds only the status of each part | Pass |
| AC-6 | `test_settings.py`, and the app started without settings | Exit code 1 and `DB_PASSWORD: Field required`; `.env.example` matches the settings class | Pass |
| AC-7 | Tests with a fake key and password | Absent from printed settings, logs, errors and tracebacks | Pass |
| AC-8 | `test_openai_api_is_blocked` | The connection is blocked | Pass |
| AC-9 | CI on push | Both jobs pass: checks and secret scan | Pass |
| AC-10 | Search of the code and `uv.lock` | No `openai` package or import; spend is $0 | Pass |

## How the fresh clones differed from a real newcomer

- They used their own Compose project name, so the existing database volume was not reused.
- The WSL2 run set `DB_PORT=5435`, because both ran at once. The PowerShell run kept the default, 5434.
- `DB_PASSWORD` was set by a script, not in an editor.
- PowerShell used `wsl docker`. **Docker Desktop was not tested**, and neither was `winget install`, because `uv` was already on Windows.

## Constitution

Rule 5 holds: the code has no `eval` or `exec`. Rule 2 holds: only `scripts/profile_finqa.py`, an analysis script outside the application, reads label fields. Rule 7 holds: no results are reported. Rules 1, 3, 4, 6, 8, 9 and 10 have no code to check yet.

## Known limits

- The secret scan reads only the commits in each push. The seven commits before CI existed were scanned locally with the same version, gitleaks 8.24.3, and were clean.
- A database that freezes in the few milliseconds between connecting and answering could still hang one health check.
