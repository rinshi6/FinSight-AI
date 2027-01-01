# Phase 11: PDFs and SEC data

**Status:** Approved in advance by the owner on 31 December 2026, not yet reviewed · **Requirements covered:** FR-13, FR-14, FR-15 · **Constitution:** 3, 6, 7, 16, 17

## Goal

You can upload a company's report as a PDF, ask questions about it, and open the page that an answer comes from. You can also import a company's yearly figures from the SEC, the US financial regulator, each with a link to its filing.

Phase 13 showed that finding the right page decides most answers, and that 12 of 15 missed questions did not say which company they meant. So a question can now be limited to one report.

## Verified facts

Checked on 1 January 2027.

| Fact | Source |
| --- | --- |
| The SEC allows at most 10 requests per second, over all machines together | [Developer resources](https://www.sec.gov/about/developer-resources) |
| Programs must name themselves in the user agent, with a contact email | [Accessing EDGAR data](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) |
| One call to `companyfacts` returns all reported values of a company as JSON | [EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) |
| `pypdfium2` 5.16.1 is BSD or Apache, and reads 372 pages with the position of every letter in 9 seconds | PyPI and a trial |
| Both table methods of `pdfplumber` fail on the balance sheets of Apple and Coca-Cola: one joins label and numbers, the other cuts words in half | Trial on real reports |
| Finding columns by the right edge of their numbers reads the rows and columns of the statements of Apple, Coca-Cola, Equifax and Ally | The same trial |
| That rule mixes two text columns on a page of JPMorgan, so such pages must be split first | The same trial |
| Our number reader understands `$ 29,943`, but not `(19,154)` and not a long dash | Run against `read_cell` |

The SEC facts come from search results of its own pages, because those pages refuse programs without a contact address. They are read again in full before the first request.

## Behaviour

**Upload**

1. A PDF is uploaded with a name, and optionally a ticker and a fiscal year. Each page with text becomes a document with the same kind of evidence as a FinQA page.
2. Refused with a clear error: anything that is not a PDF, more than 30 MB, more than 500 pages, a PDF with a password, a damaged one, and one without text, such as a scan.
3. Parsing runs in a process of its own and is stopped after 120 seconds. The service keeps answering meanwhile, and only one file is parsed at a time.
4. The same file is not stored twice. The answer names the one that exists.
5. Uploads can be listed, processed again and deleted. Deleting removes the file, its pages and their evidence. FinQA pages cannot be deleted.
6. If anything fails, nothing of the upload stays behind.

**Questions and sources**

7. A question or a search can be limited to one upload.
8. Every source names its page, and the original PDF can be opened at it.
9. Instructions inside a document are data. They change no answer, no setting and no other document.
10. Experiments search only FinQA pages, so an upload never changes a measured result.

**SEC data**

11. A command imports the yearly figures of a company by its ticker: income statement, balance sheet and cash flow.
12. Without a contact address in `.env` it stops before the first request and says what is missing. The address is sent to the SEC only, and never logged.
13. At most 5 requests per second leave the program, also when two commands run. If the SEC refuses, the program stops and does not try again at once.
14. Each value keeps its unit, period, form and filing number. A value that the SEC does not have stays missing, with no estimate.
15. If a later filing reports another value for the same period, the later one counts, and the filing number shows it.

**Protection**

16. The service answers only requests for its own host name. Until now it could only read, and now a foreign web page could otherwise try to change data.

## Acceptance criteria

| ID | Criterion | Proof |
| --- | --- | --- |
| AC-1 | At least 20 tables from at least 5 companies are checked by hand against the page. At least 95% of their value cells have the right value, row label and column header | Stored expected tables, a report, and a test that repeats it |
| AC-2 | The rules are fixed before at least 10 of these tables are measured, and both groups are reported apart | The same report and the commits |
| AC-3 | The page of a source opens in the PDF, and the cited text is on it | A test on every evidence unit of a PDF |
| AC-4 | Type, size, pages, password, damage and missing text each give their own error, and nothing is stored | Tests for each |
| AC-5 | Parsing that takes too long is stopped, and the service answers meanwhile | Test |
| AC-6 | Instructions in a document change nothing | The same questions with and without them, in a stored run with the real model |
| AC-7 | Delete and process again leave no remains, and FinQA pages cannot be deleted | Tests against the database |
| AC-8 | The results of Phase 13 stay the same when uploads exist | Test on the search of the experiments |
| AC-9 | SEC access terms are read again. The limit of 5 requests per second and the missing address are enforced in code | Dated note and tests |
| AC-10 | Imported values equal the published ones for at least 3 companies, each with a link to its filing | Comparison with their reports |
| AC-11 | A request with a foreign host name is refused | Test |

AC-9 and AC-10 need the owner's contact address. Everything else does not.

## Out of scope

- Scanned pages. They would need text recognition, and a wrongly read digit would look like a fact.
- Tables that continue on the next page are read as two tables.
- Accounts and ownership (Phase 12). The service listens only on this computer until then.
- Comparing companies (Phase 12).
- Changes to FinQA's parsing rules. They stay frozen.

## Settled here

- **Our own rule for tables instead of Docling.** Docling needs `torch`, which adds gigabytes and much memory. It comes back if AC-1 fails.
- **PDF and SEC are two paths.** The SEC publishes filings as web pages and structured data, and its structured values need no PDF reader.
- **The files for AC-1 are not in the repository.** They belong to the companies. The list of addresses and checksums is.

## What the owner has to do

Put a contact address of your choice into `.env` as `SEC_CONTACT_EMAIL`. The SEC sees it with every request.
