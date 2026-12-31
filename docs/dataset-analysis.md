# FinQA dataset analysis

**Source:** [czyssrs/FinQA](https://github.com/czyssrs/FinQA), commit `0f16e2867befa6840783e58be38c9efb9229d742` (5 June 2022), MIT licence.
**Measured:** 31 December 2026 with [scripts/profile_finqa.py](../scripts/profile_finqa.py).

To reproduce every number in sections 1 to 4:

```powershell
git clone --depth 1 https://github.com/czyssrs/FinQA.git data/raw/FinQA
uv run --no-project --python 3.12 --with tiktoken python -I scripts/profile_finqa.py data/raw/FinQA --tokens
```

## 1. Splits

| Split | Questions | Pages | Tickers | Labels | Use |
| --- | --- | --- | --- | --- | --- |
| train | 6,251 | 2,110 | 135 | yes | Development, prompt examples |
| dev | 883 | 299 | 97 | yes | Tuning and comparison |
| test | 1,147 | 380 | 100 | yes | One final run |
| private_test | 919 | 303 | 93 | no | Unlabelled inference |

There are 2,789 unique pages from 137 tickers, for the years 1999 to 2019.

- Train, dev and test share **no pages**, but they share most companies. Results show how the system handles new pages, not new companies.
- **All 303 private-test pages are also test pages.** Private test is therefore not an independent set, and test labels must never be used while running on it.

## 2. Fields

### Safe for inference

| Field | Meaning |
| --- | --- |
| `id` | `TICKER/YEAR/page_N.pdf-K`, where K numbers the question on that page |
| `filename` | The page the question belongs to |
| `pre_text`, `post_text` | Lists of sentences before and after the table |
| `table` | Cleaned table as rows of strings; row 0 is the header |
| `table_ori` | The table before cleaning, with original capitals and punctuation |
| `qa.question` | The question |

### Evaluation only

| Field | Meaning | In README |
| --- | --- | --- |
| `qa.program` | Gold calculation, such as `subtract(5829, 5735)` | yes |
| `qa.program_re` | The same program, nested | yes |
| `qa.gold_inds` | Gold evidence, keyed `text_i` or `table_i` | yes |
| `qa.exe_ans` | Result of running the gold program | yes |
| `qa.answer` | Answer as the annotator typed it | no |
| `qa.explanation`, `qa.steps` | Annotator notes and step detail | no |
| `qa.ann_table_rows`, `qa.ann_text_rows` | Gold evidence positions | no |
| `qa.model_input` | Evidence given to the authors' generator | no |
| `qa.tfidftopn` | Output of the authors' TF-IDF step | no |
| `table_retrieved`, `text_retrieved` and their `_all` versions | Output of the authors' trained retriever | no |

**The biggest trap is `qa.model_input`.** The name sounds harmless, but it holds all the gold evidence for 100% of train, 81.1% of dev and 79.8% of test. Feeding it to the model would hand over most of the retrieval task. This is why the project uses an allowlist: a blocklist built from the README would have missed it.

## 3. Questions

These figures cover the 8,281 labelled questions.

| Steps | Questions | Share |
| --- | --- | --- |
| 1 | 4,894 | 59.1% |
| 2 | 2,709 | 32.7% |
| 3 or more | 678 | 8.2% |

| Evidence | Questions | Share |
| --- | --- | --- |
| Table only | 5,170 | 62.4% |
| Text only | 1,939 | 23.4% |
| Table and text | 1,172 | 14.2% |

| Operation | Count | Share |
| --- | --- | --- |
| `divide` | 5,901 | 46.3% |
| `subtract` | 3,676 | 28.9% |
| `add` | 1,952 | 15.3% |
| `multiply` | 759 | 6.0% |
| `table_average`, `table_max`, `table_sum`, `table_min` | 281 | 2.2% |
| `greater` | 154 | 1.2% |
| `exp` | 9 | 0.1% |

Subtract, divide, or both make up three quarters of all operations, so selecting the right row and column matters more than hard mathematics. `exp` and the table operations are too rare for a separate accuracy claim.

`greater` returns `yes` or `no`. The 154 yes/no answers are the only ones that are not numbers.

## 4. What the data means for the design

| Finding | Measured | Consequence |
| --- | --- | --- |
| Numbers in gold programs come from the page | 99.8% of 18,728 literal operands | Requiring a source for every operand is realistic |
| Percent answers are stored as fractions | 90.3% fraction, 3.5% times 100, 6.2% neither | Store ratios as fractions; expect some unavoidable errors |
| Pages are short | Mean 875 tokens, P95 1,364, maximum 3,063 | A full page is a cheap, strong baseline that RAG has to beat |
| Little evidence is needed | 1.7 items per question on average | Recall@3 and Recall@5 are meaningful |
| Row labels can repeat | 4.5% of pages | Identify cells by position |
| Some text is only a full stop | 8.0% of text items | Skip when indexing, but keep the original numbering |
| Some questions appear on several pages | 199 questions | A question alone may not identify its page |

### Number formats to handle

| Raw | Value | Note |
| --- | --- | --- |
| `$ 6427` | 6427 | |
| `$ -23158 ( 23158 )` | -23158 | Negative, with the original repeated in brackets |
| `10% ( 10 % )` | 0.10 | Repeated percentage; count it once |
| `const_100`, `const_m1` | 100, -1 | Approved constants |

Units such as "in millions" usually appear in the header or surrounding text, not in the cell.

## 5. The official evaluator

Read from `code/evaluate/evaluate.py`. It reproduces `exe_ans` for all 8,281 gold programs with no mismatches.

- **It scores programs, not answers.** A system that returns only a number cannot get an official score. Experiment 1 therefore needs our custom answer-match metric, which is computed for every experiment.
- **It divides by the number of predictions submitted.** Leaving out failures raises the score. The bundled example file has 1,050 predictions against 1,147 questions; it scores 0.7000 execution and 0.6876 program accuracy.
- **It uses exact equality** after rounding to five places, with binary floats.
- **Repeated row labels resolve to the last row**, for `table_*` operations. This affects 3 of 281.
- **Program accuracy** compares symbolic structure, so `add(a, b)` equals `add(b, a)`.
- **Match evidence by ID, not text.** Some table evidence differs from the repository's own row template in comma spacing.

## 6. Reference scores

On the public test set, from the [FinQA paper](https://arxiv.org/abs/2109.00122) and the repository README:

| System | Execution accuracy | Program accuracy |
| --- | --- | --- |
| Human experts | 91.16 | 87.49 |
| FinQANet (RoBERTa-large), corrected in 2022 | 61.24 | 58.86 |
| Non-expert crowd | 50.68 | 48.17 |

The dataset has been public since 2021, so current models may have seen it in training. Differences between our own experiments are more trustworthy than any absolute score.

## 7. Limits

- Each document is one page. There are no full filings, PDF files or page coordinates.
- There are no complete financial statements, so company comparison and trend analysis need other data.
- No question is labelled unanswerable. Abstention needs a custom test set, for example with the evidence removed.

## 8. Other sources

| Source | Checked | Still to verify |
| --- | --- | --- |
| [ConvFinQA](https://github.com/czyssrs/ConvFinQA) | MIT licence; 3,037 / 421 / 434 conversations | Overlap with FinQA splits, since conversations are built from FinQA questions |
| [TAT-QA](https://github.com/NExTplusplus/TAT-QA) | Code MIT, data CC BY 4.0 | Its evaluation method |
| [SEC EDGAR](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) | At most 10 requests per second; clients must identify themselves with a contact | API terms and key requirements, as the API page refused automated access |

The SEC contact requirement means a real address has to be sent. It will be a setting that you fill in, never a value in the code.
