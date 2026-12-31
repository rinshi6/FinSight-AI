---
name: finqa-dataset
description: Verified facts and traps in the FinQA dataset, covering fields, label leakage, evidence IDs, number formats and splits. Use when loading, parsing, indexing, sampling or prompting with FinQA data.
---

# Working with FinQA

Full analysis: `docs/dataset-analysis.md`. Re-measure with `scripts/profile_finqa.py`.

## Leakage: allowlist only

The inference path may read `id`, `filename`, `pre_text`, `post_text`, `table`, `table_ori` and `qa.question`. Nothing else.

Undocumented fields carry labels. `qa.model_input` already contains all gold evidence for 100% of train and about 80% of dev and test. `qa.tfidftopn`, `table_retrieved*`, `text_retrieved*`, `qa.steps`, `qa.ann_*`, `qa.answer` and `qa.explanation` are also off limits.

Prompt examples come from train only. Never use dev or test examples in a prompt.

## Splits

Train 6,251, dev 883, test 1,147, private test 919. Tune on dev. Run test once per release candidate. All private-test pages also occur in test, so never look at test labels while working on private test.

## Evidence IDs

- `text_i` indexes `pre_text + post_text` as one list.
- `table_i` indexes table rows, and `table_0` is the header.
- Filtering out filler sentences such as `"."` must not renumber the rest.
- Compare evidence by ID. Text can differ in comma spacing.
- Refer to cells by position, because row labels repeat on 4.5% of pages.

## Numbers

| Raw | Value |
| --- | --- |
| `$ -23158 ( 23158 )` | -23158; the brackets repeat the original |
| `10% ( 10 % )` | 0.10, counted once |
| `const_100`, `const_m1` | 100, -1 |

Units such as "in millions" are usually in the header or nearby text. If the unit is unknown, record it as unknown. Never guess.

## Limits

Each document is one page. There are no PDFs, page coordinates, full statements or unanswerable questions. Do not promise features that need them.
