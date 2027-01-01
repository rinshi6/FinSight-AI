# Plan: Phase 11

**Status:** Approved in advance by the owner on 31 December 2026, not yet reviewed · **Spec:** [spec.md](spec.md)

## Concepts first

- **A PDF has no tables.** It only says which letter stands where. What looks like a row is a set of words at the same height. What looks like a column is numbers that end at the same place, because accountants align them on the right. Our reader rebuilds the table from these two facts.
- **Development and held-out tables.** Rules that are improved until ten tables work say little about the eleventh. So the rules are fixed on one group of reports and then measured once on another.
- **Row-level security** lets the database decide which rows a login may change. A mistake in our code then cannot damage FinQA's pages, because PostgreSQL refuses.
- **DNS rebinding.** A web page can make a browser send requests to a service on your own computer under another name. Checking the host name stops that.

## Approach

```mermaid
flowchart LR
    upload[PDF] --> checks[Size and type]
    checks --> worker[Process of its own: words, columns, tables]
    worker --> notation[FinQA's notation]
    notation --> build[build_page, unchanged]
    build --> embed[Embeddings]
    embed --> db[(One transaction)]
```

**Reading a page.** `pypdfium2` gives each letter with its position. Letters become words, and words with the same baseline become lines. A page with two text columns is split at the gap between them. Lines that end in numbers form a table, and numbers with the same right edge form a column. The lines above give the headers.

**One document for each page,** as with FinQA. So search, the engine, the checks and the citations work without a change. A page can hold several tables, and their rows are numbered on.

**FinQA's notation.** `(19,154)` becomes `-19,154 ( 19,154 )`, a long dash becomes `-`, and text is written in lower case. Then the frozen reader understands it. The original stays in the PDF.

**Storing.** The PDF, its pages, their evidence and the missing embeddings are saved in one transaction. If a step fails, nothing stays.

**SEC.** A command reads `companyfacts` for one company, keeps yearly values of about 25 chosen figures, and stores them with their filing number.

## Files

| Path | Purpose |
| --- | --- |
| `ingestion/pdf_words.py` | Letters to words, and the limits on pages, password, damage and text |
| `ingestion/pdf_tables.py` | Words to columns, lines, tables and headers |
| `ingestion/pdf.py` | The process of its own, and FinQA's notation |
| `documents/uploads.py` | Save, list, process again and delete |
| `api/uploads.py` | The endpoints |
| `ingestion/sec.py`, `scripts/sec.py` | Requests with limit and address, and the import |
| `documents/companies.py`, `api/companies.py` | Yearly figures |
| `evaluation/pdf_report.py`, `scripts/pdf_tables.py` | AC-1 and AC-2 |
| `evaluation/pdf_tables/` | Addresses, checksums and the tables checked by hand |
| `migrations/0005`, `0006` | Uploads, and yearly figures |

## Interfaces

| Endpoint | Purpose |
| --- | --- |
| `POST /uploads?name=&ticker=&fiscal_year=` | The PDF is the body, with the type `application/pdf` |
| `GET /uploads` | List |
| `GET /uploads/{id}/pdf` | The original. `#page=12` opens a page |
| `POST /uploads/{id}/process` | Read it again with the current rules |
| `DELETE /uploads/{id}` | Remove everything |
| `GET /companies`, `GET /companies/{ticker}/financials` | Imported figures |

`/chat` and `/search` accept `upload_id`. IDs look like `upload/3fa9c1d2ab77/page_12#table_3_c1`. The number is the start of the file's checksum, so the same file always gets the same ID.

**Tables:** `upload` (ID, name, checksum, size, pages, time, the file itself), `document.upload_id`, and `company` and `company_fact`. Ticker and year may be missing for uploads.

**Permissions.** The API's login may add and delete rows only where the ID begins with `upload/`. The rule is in the database.

## Alternatives rejected

| Option | Why not |
| --- | --- |
| `pdfplumber` | About 0.5 seconds a page, so three minutes for 372 pages. `pypdfium2`, which it is built on, needs 9 seconds. Its table methods failed on our trial |
| Docling | Needs `torch`, gigabytes in size. It comes back if AC-1 fails |
| Files on the disk | Database and disk can disagree after a crash. In the database, one transaction covers both. At 30 MB a file this is fine for one user |
| A queue for background work | One user, and a large file takes under a minute. A cloud host that cuts long requests would change that (Phase 16) |
| Form upload | Needs another package. A PDF as the body needs none, and a foreign web page cannot send it without permission |

## Dependencies

| Package | Version | Licence | Why |
| --- | --- | --- | --- |
| `pypdfium2` | 5.16.1 | BSD-3-Clause or Apache-2.0 | Reads letters with positions. 5.6 MB, no further packages |

## Test strategy

Small PDFs are written by the tests themselves, so nothing foreign is in the repository. Each limit has one. Real reports are tested only where they were downloaded, like the dataset tests.

| Criteria | Proof |
| --- | --- |
| AC-1, AC-2 | `scripts/pdf_tables.py` and `docs/pdf-report.md`. The development group is committed before the held-out group is measured |
| AC-3 | Every cited text is found on its page of the PDF |
| AC-4, AC-5 | Unit tests, one with a parser that never ends |
| AC-6 | Ten questions on a report, with and without a page full of instructions |
| AC-7, AC-8 | Database tests, also with the API's login |
| AC-9, AC-10 | A false SEC in tests. The real import waits for the address |
| AC-11 | Test with a foreign host name |

## API cost

Embeddings for a report of 150 pages cost about $0.003, at most $0.05 per upload. AC-6 needs about 20 questions, so about $0.01. Together well below $0.25.

## Constitution check

- **Rule 3:** every value keeps its page, row and column.
- **Rule 6:** a header that is not found stays empty. A scan is refused and not guessed.
- **Rule 7:** the report on tables names the checksums of the files.
- **Rule 9:** the experiments use an index built from FinQA only, so no result moves.
- **Rule 16:** text from a PDF goes to the model as data, as with FinQA.
- **Rule 17:** the contact address is a secret setting. The process that reads the PDF gets no settings at all.
