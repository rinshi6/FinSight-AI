# Phase 4 verification

Checked on 31 December 2026 at commit `2751b7a`, on Windows 11, in WSL2, and in [CI](https://github.com/rinshi6/FinSight-AI/actions/runs/52964869640).

| ID | Proof | Observed | Result |
| --- | --- | --- | --- |
| AC-1 | `test_migrations.py` | An empty database goes up, down and up again. After the rollback only Alembic's own table is left, without rows. Code and database match, including `CHECK` rules and sorting, and an added column is noticed in both schemas | Pass |
| AC-2 | `test_permissions.py`, `test_app_login.py`, and a query on the loaded database | The owner reads a row from every `eval` table, and `finsight_app` gets `permission denied` on each. It has three read rights, belongs to no other role, and 17 attempts to write, create or gain rights are refused | Pass |
| AC-3 | `test_walking_through_the_list_gives_every_document_once`, `test_odd_parameters_are_refused_and_named` | Every document exactly once with limits of 1, 3 and 100. Limits of 0 and 101 are refused | Pass |
| AC-4 | `test_errors.py`, `test_documents_api.py` | All six situations share one format, with the request ID from the header. Rejected values are not repeated | Pass |
| AC-5 | `test_loaded_data.py`, `test_load.py` | 2,789 documents, 80,935 evidence units, 67,258 cells, 9,200 questions and 7,134 labels, none from test. A second load gives the same checksums | Pass |
| AC-6 | `test_every_page_comes_back_equal` | All 2,789 pages are equal to those built from the files, down to the last decimal place | Pass |
| AC-7 | `test_a_broken_last_record_leaves_the_earlier_rows`, `test_a_failure_after_the_pages_undoes_them_too` | The earlier rows are unchanged in all four cases | Pass |
| AC-8 | `test_public_tables_hold_only_allowed_columns`, `test_responses_hold_only_allowed_fields` | Only allowlisted columns and fields | Pass |
| AC-9 | `test_unreachable_database_gives_503_within_3_seconds`, `test_database_that_stops_later_gives_503_within_3_seconds`, and a real stop in both temporary setups | 503 after 2.0 seconds in PowerShell and 0.01 in WSL2, with no internal detail. The service recovers when the database is back | Pass |
| AC-10 | The README in new folders, and an upgrade from commit `26920ba` | See below | Pass |

## Setup and upgrade

- **New folders:** cloned from GitHub in PowerShell and in WSL2, and followed the README. All 300 tests pass on both, the API lists 27 documents for `ADI`, and no committed file changes.
- **Upgrade:** a Phase 2 installation got the new structure and all data. It kept its volume, and a marker row written before the upgrade was still there. Without the new setting, the command stops and names `DB_APP_PASSWORD`.

The clones used ports 5436, 5435 and 5438, their own Compose project names, and passwords set by a script. Docker Desktop and `winget install` are still untested.

## Constitution

- **Rule 2, labels:** a login without rights on `eval`, the import ban, and no test labels in the database. In the application, only `backend/app/evaluation/` imports evaluation code. The migrations and scripts do too, and neither runs in the API.
- **Rule 3, origin:** every cell keeps its raw text and ID, and the database rejects a scale without a source.
- **Rule 4, fractions:** `23.60 %` is stored and returned as `0.2360`.
- **Rule 5, generated code:** there is no `eval(` or `exec(` in the application or the scripts.
- **Rule 6, missing:** the database rejects a cell with neither a value nor a reason, or with both.
- **Rule 7, results:** every figure here comes from a test or a command run on this date.
- **Rule 9, test:** the loader refuses test labels.
- **Rules 1, 8 and 10** have no code to check yet.

## Found and fixed during this phase

- PostgreSQL lets every login create temporary tables and large objects. The migration takes both rights away.
- Right after loading, reading a page scanned the whole cell table. Loading now ends with `ANALYZE`.
- CI failed on `3ea56bc`, because a test helper did not really close connections on Linux. Fixed in `64b4f4d`.

## Known limits

- CI does not download FinQA, so the 19 tests on the real files run only on a developer's machine.
- The separate login protects against mistakes. On a developer's machine, `.env` holds both passwords.
- `finsight_app` can see the names of the `eval` tables and their columns in the system catalog, but not their contents.
- A database that freezes, and does not stop, can make a document request wait without end. The health check is not affected.
- When two full test suites ran at once in one earlier run, a health check took 3.3 seconds. The limit of 3 seconds holds on a machine that is not overloaded.
- The API ignores a parameter it does not know, such as `year` instead of `fiscal_year`.
