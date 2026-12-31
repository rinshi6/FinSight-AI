# Phase 3: Dataset

**Status:** Approved, 31 December 2026 · **Requirements covered:** FR-01, FR-02, FR-03, NFR-01

## Goal

One command downloads FinQA, proves it is the exact version we measured, and turns it into two separate sets: records the model may see, and labels it may not. Every number on a page becomes a typed value that still points to its original text.

Every later result depends on this. A leaked label or a dash read as the number 2014 would look like a model success or failure when it is neither.

This phase costs nothing to run and makes no OpenAI calls.

## Verified facts

Measured on 31 December 2026 from commit `0f16e2867befa6840783e58be38c9efb9229d742`, which is still the newest upstream. Facts marked *new* were added to the [dataset analysis](../../docs/dataset-analysis.md) in this phase.

| Fact | Consequence |
| --- | --- |
| The four JSON files total 109 MB and can be downloaded one by one | No Git clone is needed |
| Split sizes, page counts and field lists match the analysis | The allowlist still holds |
| *New:* 726 IDs exist in both `test` and `private_test`, 725 of them for different questions | A question is identified by split and ID. ID alone would overwrite records |
| *New:* a page's content is identical every time it appears | Store each of the 2,789 pages once |
| *New:* cleaning turned characters into their code numbers: `–` became `2013`, `—` became `2014`, `’` became `2019`, `•` became `2022` | Some "years" are not years |
| *New:* where the cleaned and original tables line up, 1,006 body cells hold only such a number, and 1,002 of them are really dashes | An empty cell can read as 2014 |
| *New:* `table_ori` keeps the true character, but 482 of 2,789 pages do not line up cell by cell. Matching rows by their digits works for 2,441 of the 2,494 body rows on those pages | Repair from the original where possible; otherwise mark the value unknown |
| *New:* five shapes cover 94% of body cells: `9`, `$ 9`, `-9 ( 9 )`, `9% ( 9 % )`, `$ -9 ( 9 )`. The rest includes `( 1 ) % (  % )`, `( $ 41317 )`, `$ 15.2 million` and ranges | The parser needs a tested rule for each shape, and an "unknown" result |
| *New:* when a cell is negative, gold programs use the positive number 415 times and the negative one 190 times (train and dev) | A sign difference is a choice made by the question, not a parsing error |
| *New:* 259 of 16,135 gold operands in train and dev drop a `%` that the page has, and 24 are not on the page | These are the expected exceptions |
| *New:* 887 of 2,789 pages never mention thousands, millions or billions | The scale is often unknown |

## Behaviour

### Download

1. One command downloads the four files and the licence at the pinned commit into `data/raw/`.
2. Each file's SHA-256 is compared with a value stored in the repository. On a mismatch the command fails, names the file, and leaves nothing that a later step could use.
3. Running it again with correct files present downloads nothing.
4. An interrupted download never looks like a complete one.

### Separation

5. Inference records are built by copying the allowlisted fields. Unknown fields are never copied, so a new field in the source cannot leak.
6. Labels are written to a different file, with a different type. Code outside `evaluation` cannot import the label type or its loader, and CI checks this. This starts the import check promised in [decision 1](../../docs/decisions.md).
7. A question's key is its split and ID. Loading fails if a key repeats.
8. `private_test` has no labels, and asking for them is an error.

### Numbers

9. Every table cell and every number in the text gives a value, or an explicit "unknown" with a reason. Nothing is guessed or silently dropped.
10. Each value keeps its raw text, its evidence ID, sign, percent flag, currency and scale. Percentages are stored as fractions, so `23.6% ( 23.6 % )` is `0.236`, counted once.
11. Values are exact decimals, not binary floats.
12. A scale such as "in millions" is recorded only when the page states it, along with where it was found. Otherwise it is unknown.
13. A dash means "no value reported". It is stored as missing, not as zero and not as 2013 or 2014.
14. A cell that reads only `2013` or `2014` is checked against the original table. If the original cannot settle it, the value is unknown.
15. Original text is never changed. Repaired values are stored beside it. Whether the model sees raw or repaired text is decided by experiment in Phase 6.
16. Evidence IDs follow FinQA's numbering. Skipping filler text never renumbers the rest.

### Outputs

17. Processed data is written to `data/processed/`. The same input gives identical files.
18. A report lists every gold operand in train and dev that does not match exactly, with its question ID and one reason: sign, percent written without `%`, or not on the page.
19. For test, the report gives only totals. It is run once the rules are final, and the rules do not change afterwards.
20. A notebook explores train and dev labels, plus page structure for all splits, and explains the findings in plain language.
21. A tuning sample of 100 dev question IDs is stored in the repository. The file holds IDs only, not their categories.
22. The profile script and the dataset analysis are extended with the new facts above, so each one can be reproduced.

## Acceptance criteria

The first six come from the roadmap, made specific.

| ID | Criterion | Proof |
| --- | --- | --- |
| AC-1 | The download is pinned, and a changed byte, a missing file or an interrupted download fails with the file's name | Unit tests with a local server, and one real download |
| AC-2 | Splits hold 6,251 / 883 / 1,147 / 919 questions and 2,789 unique pages | Dataset test |
| AC-3 | Inference records contain only the allowlisted fields, also when a made-up field is added to the source | Unit test, and a search of the processed files for every other field name |
| AC-4 | Every gold operand on its page is parsed to the same number, ignoring sign and percent scale. At least 95% also match in sign and scale. Every exception in train and dev is listed with a reason | Generated report and a dataset test |
| AC-5 | The notebook runs from top to bottom | A command that executes it |
| AC-6 | The tuning sample has 100 unique dev IDs, split across steps (1, 2, 3 or more) and evidence source (table, text, both) in proportion to dev, and is the same on every run | Unit test that rebuilds it |
| AC-7 | Code outside `evaluation` cannot import labels | Import check in CI, shown to fail on a deliberate violation |
| AC-8 | All 726 shared IDs keep both of their questions | Dataset test |
| AC-9 | None of the 1,002 known false years becomes a value, and the 4 genuine numbers survive, including `$2,013` and `$2,014` | Dataset test |
| AC-10 | Each number shape in the facts table has a test, and an unreadable cell gives "unknown" | Unit tests |
| AC-11 | Two builds from the same input give identical files | Dataset test comparing checksums |

Unit tests use small invented pages, so CI needs no download. Dataset tests need the real files, run locally, and fail with the download command if the files are missing.

## Out of scope

- Loading the data into PostgreSQL, and the `eval` schema (Phase 4)
- Running gold programs (Phase 5)
- Embeddings and indexing (Phase 7)
- ConvFinQA, TAT-QA and SEC data
- Correcting FinQA's labels, even where they look wrong

## Choices made

- **Download single files, not the repository.** It is smaller, and each file has its own checksum.
- **Proportional sample.** An equal split would show more about rare types, but its overall accuracy would not represent dev. The cost: only about 8 of the 100 questions need three or more steps, so tuning says little about them.
- **A sign difference is reported, not "fixed".** `-134 ( 134 )` is stored as -134. Choosing to use 134 belongs to the calculation program.
- **A dash is missing, not zero.** In accounts it often does mean zero, but the page does not say so, and constitution rule 6 applies.
- **Test operands are counted, not listed**, so test labels cannot shape the parser (rule 9).

## Constitution check

- **Rule 2, labels:** behaviours 5 to 8, proven by AC-3 and AC-7.
- **Rule 3, origin:** every value keeps its evidence ID.
- **Rule 4, fractions:** behaviour 10.
- **Rule 6, missing:** behaviours 9, 12, 13 and 14.
- **Rule 9, tune on dev:** behaviours 19 and 20.
- **Rule 14, dependencies:** the plan will justify each one.
- **Rules 1, 5, 7, 8 and 10** have nothing to govern yet. The counts here describe the dataset, not our system.

## Open questions

None. The choices above can still be changed when you review.
