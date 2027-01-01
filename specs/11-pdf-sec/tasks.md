# Tasks: Phase 11

- [x] **T1: Words and tables from a page.** `pdf_words.py`, `pdf_tables.py`. First test: a table without lines, written by the test, comes back cell by cell. AC-1
- [ ] **T2: Tables checked by hand.** Ten for development, then at least ten from other companies, measured once. AC-1, AC-2. **Open:** three unseen groups gave 62.0%, 53.6% and 48.1%, so AC-1 is not met ([report](../../docs/pdf-report.md))
- [ ] **T3: PDF to evidence.** FinQA's notation, limits, and a process of its own. First test: each refused kind of file gets its own error. AC-3, AC-4, AC-5
- [ ] **T4: Uploads in the database.** Migration, permissions, save, process again, delete. First test: the API's login cannot delete a FinQA page. AC-7, AC-8
- [ ] **T5: Endpoints.** Uploads, the PDF, host names, and `upload_id` for questions. First test: a foreign host name is refused. AC-3, AC-11
- [ ] **T6: Instructions in a document.** AC-6
- [ ] **T7: SEC import.** Limit, address, yearly figures, endpoints. First test: without an address, no request leaves. AC-9
- [ ] **T8: Real import.** Needs the owner's address. AC-9, AC-10
- [ ] **T9: Record.**

**Your exercise, A11:** open three of the tables in `evaluation/pdf_tables/` next to their PDF page and compare every cell. You are done when you can say how many cells you compared and which ones are wrong.
