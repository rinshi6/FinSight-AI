---
name: finqa-dataset
description: Verified facts and traps in the FinQA dataset, covering fields, label leakage, evidence IDs, number formats and splits. Use when loading, parsing, indexing, sampling or prompting with FinQA data.
---

# Working with FinQA

Full analysis: `docs/dataset-analysis.md`. Re-measure with `scripts/profile_finqa.py data/raw`.

Prepare the files with `uv run python scripts/dataset.py`. In code, use `load_finqa`, `build_page` and, for evaluation only, `load_labels`. Do not read the raw files directly.

## Leakage: allowlist only

The inference path may read `id`, `filename`, `pre_text`, `post_text`, `table`, `table_ori` and `qa.question`. Nothing else.

Undocumented fields carry labels. `qa.model_input` already contains all gold evidence for 100% of train and about 80% of dev and test. `qa.tfidftopn`, `table_retrieved*`, `text_retrieved*`, `qa.steps`, `qa.ann_*`, `qa.answer` and `qa.explanation` are also off limits.

Prompt examples come from train only. Never use dev or test examples in a prompt.

## Splits

Train 6,251, dev 883, test 1,147, private test 919. Tune on dev, first on `evaluation/dev_sample_100.json`. Run test once per release candidate. All private-test pages also occur in test, so never look at test labels while working on private test.

## Evidence IDs

- `text_i` indexes `pre_text + post_text` as one list.
- `table_i` indexes table rows, and `table_0` is the header.
- Filtering out filler sentences such as `"."` must not renumber the rest.
- Compare evidence by ID. Text can differ in comma spacing.
- Refer to cells by position, because row labels repeat on 4.5% of pages.

## Question keys

Use `{split}:{id}`. 726 IDs exist in both test and private test, almost always for different questions.

## Numbers

| Raw | Value |
| --- | --- |
| `$ -23158 ( 23158 )` | -23158; the brackets repeat the original |
| `10% ( 10 % )` | 0.10, counted once |
| `const_100`, `const_m1` | 100, -1 |

Some "numbers" are damaged characters: `2013` and `2014` can be dashes, `2019s` an apostrophe, `201c` a quotation mark, `20ac` a euro sign. `build_page` repairs cells from `table_ori`. In sentences, check `may_be_dash`.

The parsing rules are frozen since the test operands were counted (31 December 2026). Do not change `numbers.py` or `pages.py` without asking the owner.

Gold programs often drop a minus sign or a `%` that the page has. That is their choice, not a parsing error.

Units such as "in millions" are usually in the header or nearby text. If the unit is unknown, record it as unknown. Never guess.

## Limits

Each document is one page. There are no PDFs, page coordinates, full statements or unanswerable questions. Do not promise features that need them.
