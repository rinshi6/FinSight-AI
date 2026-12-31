---
name: evaluation-protocol
description: How FinSight AI experiments are run, scored and reported, including official FinQA scoring traps. Use when building or running evaluations, comparing models, prompts or retrieval, or quoting any accuracy number.
---

# Evaluation protocol

## Metrics

| Metric | Type | Meaning |
| --- | --- | --- |
| Execution accuracy | official | The program's result equals `exe_ans` exactly after rounding to 5 places |
| Program accuracy | official | The program is symbolically equal to the gold one |
| Answer match | custom | The final value matches, whether or not a program exists |
| Recall@K, MRR | custom | Scored on `gold_inds` by evidence ID |
| Citation, abstention, scale-error rates | custom | Defined in the phase spec |

Experiment 1 returns no program, so only answer match can compare all six experiments. Never put official and custom numbers in one column.

## Traps

- The official script divides by the number of predictions. Submit one for every question; a failed or abstained question gets an invalid program.
- Run the official script unmodified as the source of truth, and test that our wrapper agrees with it. On its bundled example file it gives 0.7000 execution and 0.6876 program accuracy.
- The script asserts that equal programs give equal results, so a crash there is a finding to investigate.

## Running

1. State the hypothesis and the single variable being changed.
2. Print the estimated cost. Above $0.25, ask the owner first.
3. Go up one step at a time: 10 questions to catch crashes, the fixed 100-question dev sample to catch large problems, then all 883 to decide. Never decide between two options on 100 questions unless the gap is clear.
4. Use the Flex tier for single-call experiments (`--tier flex`). Reuse cached responses whenever model, prompt and evidence are unchanged.
5. Store config, git commit, dataset checksum, model ID, prompt version, prices and every raw response.
6. Never tune on test.

## Reporting

- Give a paired bootstrap 95% confidence interval for each difference. If it includes zero, say there is no clear difference.
- Break results down by steps and by evidence source, with the count in each group. Do not draw conclusions from groups below 30.
- Report cost, latency, failures and abstentions beside accuracy.
- Mention that FinQA has been public since 2021 and models may have seen it.
- Reference scores on test: experts 91.16, FinQANet 61.24 execution accuracy. Dev results are not directly comparable.

## Failure categories

Give each failure one main cause: wrong evidence, missed retrieval, wrong operation, wrong operand order, scale, sign, unit, invalid program, wrong abstention, annotation problem, API failure.
