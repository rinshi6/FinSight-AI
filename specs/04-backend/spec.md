# Phase 4: Database and backend

**Status:** Approved, 31 December 2026 · **Requirements covered:** NFR-01, and the document endpoints of FR-11

## Goal

The prepared pages move from files into PostgreSQL, and the API can list and return them. The answers go into a separate area that the API's own login cannot read, so a mistake in the code cannot leak them.

This phase costs nothing to run and needs no OpenAI key.

## Verified facts

Checked on 31 December 2026. The permission results come from a temporary `pgvector/pgvector:1.0.0-pg18` container, and the counts from `data/processed`.

| Fact | Consequence |
| --- | --- |
| The API connects as `finsight`, which is a superuser. A superuser [bypasses permission checks](https://www.postgresql.org/docs/18/role-attributes.html) | Permissions protect nothing until the API has its own login |
| A plain login without rights on `eval` gets `permission denied for schema eval`. It can still see in the system catalog that a table named `label` exists | The contents are protected, the table names are not |
| Logins belong to the whole server, not to one database. Tables and schemas can be undone in a transaction | Rolling back removes the project's tables and leaves the login |
| There are 2,789 pages, 80,935 evidence units and 67,258 table cells, all with unique IDs. The longest ID in evidence is 32 characters and the longest text is 2,052 | One ordinary database is plenty |
| 22,834 of the 42,622 cells with a value have no known scale, and 24,636 cells have no value | The reason and the source of the scale must be stored too |
| The numbers in all 62,775 sentences can be read again from the text with identical results | They need no table of their own |
| The raw table of every page can be rebuilt from its cells | The raw page needs no second copy |
| All document IDs look like `ADI/2009/page_49.pdf`. A normal FastAPI path parameter returns 404 for them, even when the slashes are encoded; a `path` parameter works | The route must accept slashes |
| FinQA does not say what the year in an ID means. On 74% of the 2,255 pages with a year in the table header or a row label, it is the latest of those years | It is stored as `fiscal_year`, and described as "the year in FinQA's ID" |
| Errors 404, 405 and 422 return `{"detail": ...}`, and 422 repeats the rejected input | They do not follow the architecture yet |
| One page has at most 94 evidence units, about 90 kB as JSON | One document fits in one response |
| Alembic 1.20.1 supports Python 3.12 and has the MIT licence | It can be the migration tool |

## Behaviour

### Database

1. One command brings an empty database to the current structure. Another takes it back to empty. Neither touches any other database.
2. The structure holds only what this phase fills:

| Schema | Table | Holds |
| --- | --- | --- |
| `public` | `document` | ID, source, ticker, year, page number |
| `public` | `evidence_unit` | ID, document, kind, position, text |
| `public` | `table_cell` | ID, evidence unit, labels, raw text, value, percent, currency, scale, **source of the scale**, **reason for a missing value** |
| `eval` | `question` | Key, split, document, question text |
| `eval` | `label` | Question key, program, result, gold evidence, printed answer |

3. The API uses its own login, `finsight_app`. It can read the three `public` tables. It cannot write, create anything, or read `eval`.
4. The API's settings do not contain the owner's database password. Only the setup and loading commands use it.
5. A cell without a value always has a reason, and a cell with a value never has one. The database rejects anything else.

### Loading

6. One command loads the pages, all 9,200 questions, and the train and dev labels. **Test labels are not loaded.**
7. Loading again gives the same rows. If loading fails halfway, the earlier data stays as it was.
8. If the processed files or the tables are missing, the command stops and names the command to run first.

### API

9. `GET /api/v1/documents` returns documents in ID order as `{"items", "total", "limit", "offset"}`. `limit` is 50 by default and at most 100. `ticker` and `fiscal_year` filter the list. No match gives an empty list, not an error.
10. `GET /api/v1/documents/{id}` returns one document with its evidence in page order, including cells. The ID is written as it is, slashes included.
11. Values and scales travel as text, such as `"15.2"`, so that no client rounds them. A missing value is `null` with its reason.
12. Every error has the form `{"error": {"code", "message", "request_id"}}`, with the same request ID as in the response header and the log.

| Situation | Status | Code |
| --- | --- | --- |
| Unknown address | 404 | `not_found` |
| Unknown document | 404 | `document_not_found` |
| Wrong method | 405 | `method_not_allowed` |
| Invalid parameter | 422 | `invalid_request`; names the parameter and does not repeat its value |
| Crash | 500 | `internal_error` |
| Database unreachable, or not set up | 503 | `database_unavailable`; the log says which |

13. `GET /api/v1/health` keeps its own form when it returns 503, because that response is a status report and not an error.

### Tests

14. Tests that write use a temporary database and remove it afterwards. The loaded data is never changed by a test.
15. CI has no FinQA files, so it runs everything on invented pages. The comparison with the real files runs only on a developer's machine.

## Acceptance criteria

AC-1 to AC-4 come from the roadmap.

| ID | Criterion | Proof |
| --- | --- | --- |
| AC-1 | Migrations apply to an empty database, roll back to empty, and apply again. The code's table definitions match them | Integration test, including Alembic's own comparison |
| AC-2 | The application's login cannot read any table in `eval`, while the owner can read the same rows. It is not a superuser, belongs to no other role, and cannot write or create | Integration test that goes through every table in `eval`, so tables added later are covered |
| AC-3 | The document list is paginated: walking through it gives every document exactly once, and a `limit` of 0 or 101 is refused | Integration test |
| AC-4 | All six error situations share one format, with the request ID from the header | Integration test, one case per row of the table above |
| AC-5 | After loading there are 2,789 documents, 80,935 evidence units, 67,258 cells, 9,200 questions and 7,134 labels, none from test. Loading twice gives identical rows | Dataset test |
| AC-6 | Evidence read back from the database equals the evidence built from the files, for every page | Dataset test |
| AC-7 | A load that fails halfway leaves the earlier rows | Integration test with a deliberate failure |
| AC-8 | No label or question field appears in a `public` table or in an API response | Test comparing column and field names with an allowlist |
| AC-9 | With the database stopped, the document endpoints answer 503 within 3 seconds and show no password, host or stack trace | Integration test |
| AC-10 | The README works from a fresh clone in PowerShell and in WSL2. A Phase 2 database gets the new structure without being recreated | Both setups run in new folders, plus an upgrade of an existing volume |

## Out of scope

- Tables for runs, queries, model calls, answers and results, which arrive with the phases that fill them (6, 7 and 13)
- Embeddings and content hashes (Phase 7)
- Calculation (Phase 5), questions to the model (Phase 6) and search (Phase 7)
- Accounts and access per user (Phase 12), uploads (Phase 11)
- Loading the test labels, which waits for the first release candidate

## Choices made

- **Fewer tables than the architecture lists.** It shows the whole MVP. An unused table still has to be migrated, and its columns would be guesses today. **Cost:** a migration in most later phases.
- **Questions sit in `eval`, next to the labels.** The API receives questions from its users and never needs the benchmark's. This table is new compared with the architecture.
- **Test labels stay out of the database.** One forgotten filter in an SQL query would mix them into a tuning result. **Cost:** one extra step before the final run.
- **Two logins, not three.** Evaluation commands use the owner's login. A separate read-only login for them can come when they run unattended.
- **Pages by `limit` and `offset`.** It is simple and lets a client jump to any page. **Cost:** it slows down far into very large lists, and rows can shift if data changes in between. Neither matters for 2,789 fixed pages.
- **Alembic for migrations,** as already decided. It replaces hand-written SQL scripts and a record of which ones have run.

**Known limit:** the separate login protects against mistakes, not against an attacker on the developer's machine, where the `.env` file holds both passwords. A deployed API will receive only its own (Phase 16).

## Needed from the owner

One new line in `.env`, the password for `finsight_app`. The task that adds it will give a command that generates one. The existing password and data stay as they are.

## Open questions

None.
