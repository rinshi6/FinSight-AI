# Plan: Phase 4

**Status:** Approved, 31 December 2026 · **Spec:** [spec.md](spec.md)

## Concepts first

**Migration.** A small script that changes the database structure one step forward, and can undo that step. Together the scripts are a history of the structure, like Git for tables. Every copy of the database gets the same steps in the same order.

**Schema.** A named folder of tables inside one database. Ours are `public` for what the application may see and `eval` for the answers.

**Role and grant.** A role is a login. A grant is one permission, such as "may read this table". A role has no permission that nobody granted, so forgetting one gives an error and not a leak.

**Least privilege.** Every program gets only the rights it needs. The API reads three tables, so it can do exactly that.

**Transaction.** A group of changes that happens completely or not at all. If loading fails in the middle, readers never notice.

**Connection pool.** Opening a database connection takes time, so the API keeps some open and reuses them.

**Pagination.** Returning a long list in parts, so that no request becomes slow because the list grew.

## Approach

Two logins use the same database. The commands use the owner's login, and the API uses one that cannot see `eval`.

```mermaid
flowchart LR
    files[("data/processed")] --> load["database.py load"]
    up["database.py upgrade"] -->|"creates login and tables"| pg
    load -->|"owner login"| pg
    subgraph pg["PostgreSQL"]
        pub[("public: document, evidence_unit, table_cell")]
        ev[("eval: question, label")]
    end
    api["API"] -->|"finsight_app, read only"| pub
    api -. "permission denied" .-> ev
```

**Tables.** The tables are described once in Python with SQLAlchemy, and Alembic compares that description with the database. The `eval` tables are described inside `app.evaluation`, so the existing import ban covers them as well: application code can neither read those tables nor import their names.

**Migrations.** One script creates both schemas and grants three read permissions. The login itself is created before the migration runs, because it belongs to the whole server and needs a password from `.env`. Its password is hashed on our side first, so it never appears in a server log.

**Loading.** The command reads the processed files, deletes the FinQA rows and copies in the new ones, all in one transaction. It uses PostgreSQL's `COPY`, which is made for bulk loading.

**Settings.** `Settings` is what the API needs and contains only the password of `finsight_app`. `OwnerSettings` is what the commands need. Both read the same `.env`, and a misspelled name is still reported.

**Errors.** One file turns every kind of failure into the shared format. Routes only say what went wrong, for example "document not found".

### Tested before writing this plan

A throwaway prototype ran on the real files against a temporary container, which has been removed.

| Question | Result |
| --- | --- |
| Do migrations apply, roll back and apply again? | Yes, in under a second. Alembic also noticed a changed column, and a missing link inside `eval` |
| Is everything read back exactly? | Yes, all 67,258 cells, including every decimal place |
| How long does loading take? | 4.3 seconds with `COPY`, against 12 with ordinary inserts, each including the delete. Reading the files adds 1 |
| Is the restricted login really restricted? | Reading `eval`, writing and creating tables were refused. **It could still create a temporary table** |
| What does a request cost? | A page of the list takes about 4 ms with a pool and 21 ms without. The largest document takes 7 ms |
| Can six programs create the login at the same moment? | Yes, when they take turns through a database lock |
| Does the password reach the server log? | No |

### Traps

| Trap | What the plan does |
| --- | --- |
| PostgreSQL lets every login create temporary tables and large objects, its built-in file storage | The migration takes both rights away, because the spec says the login cannot create anything |
| A character with code zero in an ID, a year such as `1000000000000`, or a huge `offset` makes the database refuse the query, which would become a 500 | Limits on every parameter, so the answer is 422 |
| Text order depends on the server's language settings | IDs sort by character code, so the order is the same everywhere |
| `table_1_c10` sorts before `table_1_c2` | Units and cells store their position |
| Right after a bulk load, PostgreSQL has no statistics and reads all 67,258 cells to find those of one page | Loading ends with `ANALYZE` |
| Windows PowerShell's `>>` can write a different text encoding into `.env` | The README uses a Python one-liner to add the new password |
| Rolling back deletes all data | The command demands `--delete-all-data` |

**Known limit:** a pooled connection to a database that has *frozen*, and not stopped, can wait without end. The health check has no such problem, because it opens a new connection each time. Phase 15 measures whether this needs more.

## Files

| Path | Purpose |
| --- | --- |
| `backend/app/documents/tables.py` | The three `public` tables |
| `backend/app/documents/store.py` | Saves, lists and reads documents |
| `backend/app/evaluation/tables.py` | The two `eval` tables |
| `backend/app/evaluation/store.py` | Saves questions and labels |
| `backend/app/core/errors.py` | The shared error format |
| `backend/app/api/documents.py` | The two endpoints and their response models |
| `backend/migrations/` | Alembic's setup and the first migration |
| `scripts/database.py` | The commands `upgrade`, `load` and `rollback` |
| `backend/tests/conftest.py` | A temporary database for tests |

Changed: `settings.py`, `database.py`, `middleware.py` and `main.py`; `.env.example`, `pyproject.toml`, `uv.lock`, `ci.yml`, `README.md` and the existing tests that build settings.

## Interfaces

```python
class Settings:  # the API
    db_host, db_port, db_name, db_app_password, openai_api_key, log_level


class OwnerSettings:  # the commands and the tests
    db_host, db_port, db_name, db_user, db_password, db_app_password


# app.documents.store
def save_documents(connection, pages) -> None: ...  # replaces all FinQA rows
def list_documents(connection, *, ticker, fiscal_year, limit, offset) -> DocumentPage: ...
def get_document(connection, document_id) -> StoredDocument | None: ...  # with EvidenceUnit objects


# app.evaluation.store
def save_questions(connection, questions, labels) -> None: ...  # refuses test labels
```

`get_document` returns the same `EvidenceUnit` and `TableCell` types as Phase 3, so later phases do not care whether evidence came from a file or from the database. Numbers in sentences are read again from the text by the same scanner.

| Table | Columns |
| --- | --- |
| `document` | `id`, `source`, `ticker`, `fiscal_year`, `page` |
| `evidence_unit` | `id`, `document_id`, `position`, `kind`, `text` |
| `table_cell` | `id`, `evidence_unit_id`, `position`, `row_label`, `column_label`, `raw`, `value`, `is_percent`, `currency`, `unit_multiplier`, `unit_source`, `no_value_reason` |
| `eval.question` | `key`, `split`, `document_id`, `question` |
| `eval.label` | `question_key`, `program`, `exe_ans`, `gold_inds`, `answer` |

`value` and `unit_multiplier` are PostgreSQL `numeric`, which is exact. Percentages are fractions, as in Phase 3.

```powershell
uv run python scripts/database.py upgrade    # create or update the structure
uv run python scripts/database.py load       # fill it from data/processed
uv run python scripts/database.py rollback --delete-all-data
```

One cell in `GET /api/v1/documents/{id}`, with invented values:

```json
{"id": "EXMP/2023/page_10.pdf#table_1_c1", "row_label": "revenue", "column_label": "2023",
 "raw": "$ 650", "value": "650", "is_percent": false, "currency": "$",
 "unit_multiplier": "1000000", "unit_source": "EXMP/2023/page_10.pdf#table_0",
 "no_value_reason": null}
```

## Alternatives rejected

| Option | Why not |
| --- | --- |
| SQLAlchemy's ORM, where each row becomes a Python object that tracks its changes | Our evidence types already exist, so every table would need a second class. Plain table descriptions are enough for loading and reading. See [decision 16](../../docs/decisions.md) |
| A second database for the labels | Stronger separation, but scoring could not join results to labels, and there would be two structures to migrate |
| Only the import ban, without a separate login | It checks imports. A line of SQL that reads `eval.label` would pass |
| Creating the login inside the migration | Rolling back one database would then break the login for the others |
| Granting read rights on all future `public` tables | Convenient, but a new table would be readable before anyone decided that it should be |
| Updating changed rows one by one | Faster on a second load, but rows that disappeared from the files would stay |
| Tests in the normal database, undone afterwards | `load` and `rollback` finish their own transactions, so nothing could be undone |

**Later:** Phase 7 attaches embeddings to evidence units. Deleting and reloading the units would delete those too, so that phase must revisit how loading works.

## Dependencies

| Package and version | Why | Licence | Checked against |
| --- | --- | --- | --- |
| Alembic 1.20.1 | Runs, undoes and compares migrations. Replaces hand-written SQL files and our own record of which ones ran | MIT | PyPI on 31 December 2026, and run on Python 3.12 |

It brings Mako (MIT) and MarkupSafe (BSD-3-Clause). Without Alembic we would write the bookkeeping and the comparison ourselves.

## Test strategy

Tests that write create a database named `finsight_test_` plus random letters on the project's own server, and drop it afterwards. They set the login's password to the one in `.env`, so a running API is not disturbed.

| Criterion | Proof |
| --- | --- |
| AC-1 | Integration test: up, down, only Alembic's own empty table is left, up again. Then Alembic's comparison finds no difference |
| AC-2 | Integration test: the owner reads one invented row from every table in `eval`, and `finsight_app` is refused each one. It also tries to insert, update, delete, and create a table, a temporary table and a schema |
| AC-3 | Integration test: walk through invented documents with a limit that does not divide evenly. Limits 0, 1, 100 and 101; both filters; an offset past the end |
| AC-4 | Integration test with one case per row of the error table, plus the odd requests under Traps |
| AC-5 | Dataset test on the row counts, on the splits present in `eval.label`, and on a fingerprint of all rows after a second load |
| AC-6 | Dataset test that compares `get_document` with `build_page` for all pages |
| AC-7 | Integration test that loads a file whose last record is broken |
| AC-8 | Test that compares column names and the API's response fields with an allowlist |
| AC-9 | Integration test against a closed port and against a server that never answers. In the verification, a real stop in the temporary setup |
| AC-10 | Both setups in new folders. The upgrade starts from the Phase 2 commit with its own volume |

CI runs everything except AC-5, AC-6 and AC-10. The dataset tests should take about 15 seconds longer, because they load everything twice.

**Clarified from the spec:** after a rollback, Alembic's own table `alembic_version` stays, without rows.

## API cost

None.

## Constitution check

- **Rule 2, labels:** a restricted login, the import ban, and no test labels in the database. Only `backend/migrations/` gets an exception to the import ban, because it must describe both schemas and is not part of the application.
- **Rule 3, origin, and rule 6, missing:** the source of a scale and the reason for a missing value are stored, and the database rejects a cell with both a value and a reason, or neither.
- **Rule 4, ratios:** percentages stay fractions, in the database and in the API.
- **Rule 14, dependencies:** one, listed above.
- **Rule 17, secrets:** the new password lives in `.env`, prints as `**********`, and is hashed before it is sent.
