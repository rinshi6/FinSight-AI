# Evaluation report

Six experiments on FinQA, one final test run, and what the wrong answers have in common. Finished on 1 January 2027.

FinSight AI answers a question about a company report. It searches 2,789 report pages, reads the best three, lets a language model write a calculation program, and runs that program with its own engine.

## Result

| On 1,147 test questions, run once | Correct | 95% interval |
| --- | --- | --- |
| [FinSight AI, which has to find the page itself](../evaluation/results/test/search.v4-gpt-6-luna-low-1147.json) | **42.0%** | 39.2 to 44.9 |
| [Baseline: the model alone, with the right page given](../evaluation/results/test/baseline_answer.v1-gpt-6-luna-low-1147.json) | 72.3% | 69.6 to 74.8 |

The system was chosen on other questions, where it reached 41.6%. So the result holds on questions that it was not tuned on.

**Finding the right page is the main problem.** When the right page was among the three, 62% of the answers on test are correct. When it was not, 2% are.

"Correct" means that the value is within 0.5% of FinQA's result. This is our own metric. FinQA's official scores are [further down](#official-finqa-scores). Questions without an answer count as wrong.

## The six experiments

All ran on the 883 dev questions with `gpt-6-luna` at low effort. From experiment 2 on, each reads three pages and changes one thing.

| # | System | Correct | 95% interval | No answer |
| --- | --- | --- | --- | --- |
| 1 | [Right page given, the model calculates](../evaluation/results/baseline_answer.v1-gpt-6-luna-low-883.json) | 69.7% | 66.5 to 72.6 | 47 |
| 2 | [Semantic search, the model calculates](../evaluation/results/model-semantic.v4-gpt-6-luna-low-883.json) | 40.0% | 36.8 to 43.2 | 194 |
| 3 | [Hybrid search, the model calculates](../evaluation/results/model-hybrid.v4-gpt-6-luna-low-883.json) | 41.0% | 37.8 to 44.3 | 162 |
| 4 | [Hybrid search, our engine calculates](../evaluation/results/plain-hybrid.v4-gpt-6-luna-low-883.json) | 39.5% | 36.4 to 42.8 | 240 |
| 5 | [As 4, and a refused plan may be corrected once](../evaluation/results/graph-hybrid.v4-gpt-6-luna-low-883.json) | 40.9% | 37.7 to 44.2 | 209 |
| 6 | [As 5, with reranked search](../evaluation/results/search.v4-gpt-6-luna-low-883.json) | 41.6% | 38.4 to 44.8 | 197 |

Semantic search compares meaning. Hybrid search adds shared words. Reranking lets a small local model sort the best hits again.

**What each step is worth**, on the same questions and in points. The expectations were [written down before the runs](../specs/13-evaluation/plan.md#written-down-before-the-first-run).

| Step | Expected | Measured | 95% interval | Clear? |
| --- | --- | --- | --- | --- |
| 1 → 2: the page has to be found | A large loss | -29.7 | -33.0 to -26.4 | Yes |
| 2 → 3: hybrid search | A small gain | +1.0 | -1.3 to +3.3 | No |
| 3 → 4: our engine calculates | -2 to -4 | -1.5 | -3.5 to +0.6 | No |
| 4 → 5: a second plan | About +1 | +1.4 | +0.7 to +2.2 | Yes |
| 5 → 6: reranking | +1 to +2 | +0.7 | -0.9 to +2.3 | No |

- **Only two steps make a clear difference.** Having to find the page costs 30 points. The second plan gives 31 more answers: 12 right and 19 wrong. So it also gives up some honest "no answer" replies.
- **Our engine is not more accurate than the model.** Its value is another one: every number can be traced to its source, and the arithmetic can be repeated.

**How the system was chosen.** The product may not let the model calculate, so only 4, 5 and 6 were candidates. The rule was to keep 6, today's product, unless a simpler one is clearly better. Neither is.

### By kind of question

| Correct on dev | 1 | 2 | 3 | 4 | 5 | 6 | 6 on test |
| --- | --- | --- | --- | --- | --- | --- | --- |
| One step (523 questions) | 72% | 40% | 40% | 40% | 41% | 42% | 44% of 654 |
| Two steps (287) | 71% | 44% | 47% | 45% | 46% | 45% | 43% of 409 |
| Three or more steps (73) | 48% | 25% | 26% | 19% | 25% | 25% | 23% of 84 |
| Evidence in the table (542) | 77% | 43% | 44% | 43% | 44% | 45% | 46% of 706 |
| Evidence in the text (198) | 61% | 41% | 44% | 40% | 41% | 44% | 43% of 283 |
| Evidence in both (143) | 55% | 26% | 24% | 27% | 27% | 27% | 23% of 158 |

Long calculations and evidence that is spread over text and table are the hardest, for the model alone as well.

## Finding the page

| | Dev | Test |
| --- | --- | --- |
| The right page was read | 563 of 883 | 766 of 1,147 |
| Correct when it was read | 361 (64%) | 476 (62%) |
| Correct when it was not | 6 of 320 (2%) | 6 of 381 (2%) |
| A wrong number when it was not | 166 (52%) | 201 (53%) |

The last row is the most serious one. In about half of these cases the system gives a number from the wrong page and does not say that it does not know. Its warnings hardly help: on test, 26 of 912 answers had one, and 9 of those were right.

## Why answers are wrong

The chosen system missed 516 dev questions. [Each has one main cause](../evaluation/failures/search.v4-gpt-6-luna-low-883.jsonl), given by code.

| Cause | Failures |
| --- | --- |
| The right page was not read | 314 |
| Other numbers than in FinQA's program | 85 |
| No answer, although the page was read | 32 |
| Another calculation | 30 |
| The engine refused the program | 17 |
| Wrong scale, such as thousands for millions | 16 |
| Wrong sign | 12 |
| Other, or numbers in the wrong order | 10 |

Code cannot see whether a question or a label is itself wrong. So 60 failures, picked by a hash, were read with their pages, and [each has a note](../evaluation/failures/search.v4-gpt-6-luna-low-883.notes.jsonl).

**15 where the page was not read:** 12 of the questions name no company, such as "what was the net profit margin". FinQA's questions were written for a page that the reader already had open. Without it, several pages fit.

**45 others:**

| After reading | Failures |
| --- | --- |
| The label or the question is wrong | 19 |
| Wrong evidence, often from another report or year | 9 |
| No answer, although the page has the numbers | 5 |
| Wrong operation, mostly an amount in place of a share | 5 |
| Scale | 3 |
| Sign | 2 |
| Refused by the engine | 2 |

In 9 of the 19, our answer is right. For example, one label counts "2008 through 2012" as four years, and another swaps the start and the end of a change. The scores in this report are not corrected for this. With 45 failures read, the share of such questions among the rest could be anywhere between 29% and 57%.

## Official FinQA scores

These come from FinQA's own unchanged script. Execution accuracy compares the result, and program accuracy the calculation steps. They exist only for systems that write programs, and **they must not be compared with the numbers above**.

| System | Data | Execution accuracy | Program accuracy |
| --- | --- | --- | --- |
| 4. Hybrid search, our engine | Dev | 37.9% | 31.5% |
| 5. With a second plan | Dev | 39.1% | 32.4% |
| 6. With reranked search | Dev | 40.0% | 33.7% |
| **6. The chosen system** | **Test** | **41.9%** (39.1 to 44.8) | **36.2%** (33.5 to 39.0) |
| *For reference: FinQANet, from the FinQA paper* | *Test* | *61.2%* | |
| *For reference: human experts, from the paper* | *Test* | *91.2%* | |

The references had an easier task: they were given the right page, and our system searches 2,789.

## Limits

- **The model may have seen the questions.** FinQA has been public since 2021. A high score can partly come from memory, for the baseline as well.
- **The reviewer is a language model.** Claude read the 60 failures, not a person. The project owner checks 10 of them.
- **Each experiment ran once.** The intervals cover the choice of questions, but not how much the model's answers vary between runs.
- **Test is used up for this version.** The run happened once, after everything was fixed. Its wrong answers were counted and not read.
- **One model at low effort.** Stronger models were not tried.

## What should come next

These are proposals. The measured system was not changed after the experiments.

1. **Let the user say which report is meant,** or ask when a question names no company. That was so in 12 of the 15 missed pages that were read.
2. **Say "I don't know" when no page fits.** This aims at the 166 wrong numbers from wrong pages on dev.
3. **Tell the model that "portion" and "rate" ask for a division.** It quoted an amount in 3 of the 45.
4. **Accept more forms of numbers:** words such as "three", units such as "mmboe", and values in a table's header row. Header rows would change the frozen parsing rules, so the owner decides.

Each change needs a new run on dev.

## Repeat it

Everything is stored with its code version, settings and answers. With the model's replies in the local cache, a repetition is free. Otherwise each experiment costs between $0.10 and $0.26.

```powershell
uv run python scripts/evaluate.py --system search --questions 883 --tier flex
uv run python scripts/failures.py
```
