# Plan: Phase 3

**Status:** Approved, 31 December 2026 · **Spec:** [spec.md](spec.md)

## Concepts first

**Data leakage.** The model sees something it would not have in real use, such as the answer. Scores rise and mean nothing. Leaks rarely look like leaks: here the culprit is a field with the harmless name `model_input`.

**Allowlist.** A list of what may pass, where everything else is stopped. The opposite, a blocklist, only stops what you already know about.

**Checksum.** A short fingerprint of a file. If one byte changes, the fingerprint changes. It proves that your data and ours are the same.

**Provenance.** Knowing where a value came from. Each number keeps its original text and an ID that points to its place on the page.

**Decimal and float.** Python's normal numbers cannot store 0.1 exactly. `Decimal` can, which matters when an answer must match its source.

**Stratified sample.** A small sample with the same mix as the whole, so that a result on 100 questions says something about all 883.

## Approach

Two paths start from the same raw files and never meet inside the application.

```mermaid
flowchart LR
    web["FinQA at a pinned commit"] --> dl["Download and check SHA-256"]
    dl --> raw[("data/raw")]
    raw --> allow["Copy allowlisted fields"]
    allow --> parse["Scan numbers, repair dashes"]
    parse --> inf[("pages and questions")]
    raw --> lab["Read labels"]
    lab --> labels[("labels, one file per split")]
    inf --> rep["Operand report"]
    labels --> rep
    labels --> sample["Tuning sample IDs"]
```

**One scanner for all text.** The same function finds numbers in sentences, headers, row labels and cells. A cell has a value when the whole cell is one number. A range such as `0.22% – 0.23%` has two numbers and no single value.

**Dash repair.** A body cell that reads only `2013` or `2014` is compared with the original table: by position when the two line up, otherwise by finding the row with the same digits. If that gives no clear answer, the value is unknown.

**Scale.** The most specific statement wins: the cell's own ("$ 1.2 billion"), then its row or column title, then the whole table. The whole table takes its scale from the first header cell, or else from the three sentences before the table. The ID of the source is stored with it.

A scale stays unknown when the sources disagree or say "except". Percentages, percent columns and bare numbers that could be a year never take a scale from a title or the table. Shares, rates, ratios, days and "per" values never take the table's. A missing scale can be noticed later, but a wrong one makes a value 1,000 times too large.

### Tested before writing this plan

A throwaway prototype ran on the real files. Operand checks used train and dev only.

| Question | Result |
| --- | --- |
| Is 95% reachable in AC-4? | 96.25% of 16,135 operands match exactly. 330 differ in sign, 251 lack a `%`, 24 are not on the page, and none was missed |
| How are cells that read only 2013 or 2014 resolved? | 1,322 dashes, 9 numbers, 24 unknown, on all pages |
| Speed | Under 5 seconds to load and parse everything |
| Can `ruff` enforce the import ban? | Yes, for all six import styles tried |
| Does the notebook stack run on Windows? | Yes, on Python 3.12.14 |

### Traps

| Trap | What the plan does |
| --- | --- |
| In a sentence, `2014` may be a year or a dash, and there is no original to compare | Keep the value and set `may_be_dash`. Phase 10 decides whether to accept it as an operand |
| `( 26 )` is negative as a whole cell, but may be a note number in a sentence | Treat it as negative only when it fills the cell |
| `$2,013` loses its comma and looks like a year | Compare digits with the original, not text |
| `table_ori` rows can have different lengths | Compare row by row, never by assuming a rectangle |
| A crash while downloading leaves half a file | Write to a `.part` file and rename it only after the checksum matches |

## Files

| Path | Purpose |
| --- | --- |
| `backend/app/ingestion/download.py` | Pinned commit, checksums, safe download |
| `backend/app/ingestion/finqa.py` | Reads raw files, copies allowlisted fields |
| `backend/app/normalization/numbers.py` | The number scanner |
| `backend/app/normalization/pages.py` | Evidence units, dash repair, scale |
| `backend/app/evaluation/labels.py` | Label type and loader, the only code that reads labels |
| `backend/app/evaluation/operand_report.py` | Compares gold operands with parsed values |
| `backend/app/evaluation/tuning_sample.py` | Picks the 100 IDs |
| `scripts/dataset.py` | The one command: download, build, report |
| `evaluation/dev_sample_100.json` | The chosen IDs |
| `docs/operand-exceptions.md` | The generated report |
| `notebooks/finqa_eda.ipynb` | Exploration |
| `backend/tests/unit/`, `backend/tests/dataset/` | Tests on invented pages, and tests on the real files |

Changed: `pyproject.toml` (import ban, test marker, notebook group), `scripts/check.py`, `ci.yml`, `README.md`, `scripts/profile_finqa.py`, `docs/dataset-analysis.md` and the `finqa-dataset` skill.

## Interfaces

```python
class Number:  # one number found in a piece of text
    raw: str  # "-23158 ( 23158 )"
    start: int  # position in the text
    value: Decimal  # percentages as fractions
    is_percent: bool
    currency: str | None  # the symbol, such as "$"
    unit_multiplier: Decimal | None
    unit_source: str | None  # evidence ID of "in millions"
    may_be_dash: bool


class TableCell:
    id: str  # "ADI/2009/page_49.pdf#table_1_c2"
    row_label: str
    column_label: str
    raw: str
    value: Number | None
    no_value_reason: str | None  # "dash", "empty", "text", "several numbers", "unclear"


class EvidenceUnit:
    id: str  # "ADI/2009/page_49.pdf#text_1"
    kind: "text" or "table_row"
    text: str  # never changed
    numbers: list[Number]
    cells: list[TableCell]


class Question:  # everything inference may know
    key: str  # "dev:ADI/2009/page_49.pdf-1"
    split: str
    document_id: str
    question: str
```

`Page` holds a document's ID, its raw allowlisted fields and its evidence units. `Label` holds `key`, `program`, `exe_ans`, `gold_inds` and `answer`.

Output in `data/processed/`: `pages.jsonl`, `questions.jsonl`, and `labels/train.jsonl`, `labels/dev.jsonl`, `labels/test.jsonl`. Labels are split by file so that opening the test labels is always a deliberate act.

One command does everything, and skips a download that is already correct:

```powershell
uv run python scripts/dataset.py
```

## Alternatives rejected

| Option | Why not |
| --- | --- |
| Parquet files | Our records are nested and need exact decimals, which suit JSON. It would also add pyarrow. Phase 14 can convert them for Spark. See [decision 14](../../docs/decisions.md) |
| `import-linter` for the import ban | A good tool, but `ruff` already does what we need. Reconsider it when several module boundaries need rules |
| Hugging Face copy of FinQA | A second source to trust, and our measurements come from the original repository |
| Git submodule | Downloads everything to use four files |
| Asking a language model to read odd numbers | Costs money, is not repeatable, and could invent values |
| Treating `2014` in sentences as unknown | Most are real years, so this would discard good values |

## Dependencies

Nothing new is needed to run the application: downloads and checksums use Python's standard library.

A separate `notebook` group, installed only when wanted. Versions and licences were read from PyPI on 31 December 2026, and the four ran together on Python 3.12.14.

| Package | Version | Why | Licence |
| --- | --- | --- | --- |
| pandas | 3.1.2 | Tables in the notebook | BSD-3-Clause |
| matplotlib | 3.11.2 | Charts | Matplotlib licence, similar to PSF |
| nbconvert | 7.18.0 | Runs the notebook from top to bottom | BSD-3-Clause |
| ipykernel | 7.4.0 | Runs notebook cells | BSD-3-Clause |

Without them there would be no notebook; everything else would still work.

## Test strategy

| Criterion | Proof |
| --- | --- |
| AC-1 | Unit tests against a local server: correct file, changed byte, missing file, connection cut halfway, second run downloads nothing. Then one real download |
| AC-2 | Dataset test on split sizes and page count |
| AC-3 | Unit test that adds a made-up field, and a dataset test that searches pages and questions for every other field name |
| AC-4 | Dataset test on the report: nothing missed, at least 95% exact |
| AC-5 | `uv run --group notebook jupyter nbconvert --to notebook --execute --inplace notebooks/finqa_eda.ipynb` |
| AC-6 | Dataset test that rebuilds the sample and compares it with the stored file |
| AC-7 | Unit test that runs `ruff` on a forbidden import and expects an error. The lint step in CI covers the real code |
| AC-8 | Dataset test on the 726 shared IDs |
| AC-9 | Dataset test over every aligned table, using the original as the reference |
| AC-10 | Unit tests, one for each number shape |
| AC-11 | Dataset test that builds twice into temporary folders and compares checksums |

**Changed from the spec:** AC-6 is proven by a dataset test, not a unit test, because rebuilding the sample needs the real dev file.

`scripts/check.py` runs the dataset tests as a fifth check beside the others. CI passes `--skip-dataset`, which prints that they were skipped. The README gains the dataset command, because a fresh clone would otherwise fail those tests.

**Test split.** The report command prints only totals for test, behind a separate `--final-test-totals` option. It runs once, at the end.

## API cost

None.

## Constitution check

- **Rule 2, labels:** inference code copies an allowlist and cannot import the label loader. `scripts/`, `notebooks/` and tests may, because none of them is part of the application.
- **Rule 6, missing:** a cell without a clear value stores the reason.
- **Rule 9, test:** the prototype read test labels for nothing, and the final totals come after the rules are fixed.
- **Rule 14, dependencies:** four, all optional and listed above.
