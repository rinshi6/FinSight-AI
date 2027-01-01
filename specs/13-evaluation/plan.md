# Plan: Phase 13

**Status:** Approved in advance by the owner on 31 December 2026, not yet reviewed · **Spec:** [spec.md](spec.md)

## Concepts first

- **Ablation.** To learn what a part is worth, change only that part and compare. Each of the six experiments changes one thing.
- **Paired comparison.** Two systems answer the same questions, so we look at the questions where they differ. This needs far fewer questions than comparing two separate groups.
- **Official and own metrics.** FinQA scores the *program* and its exact result. Our answer match scores the *value*, so it also works for a model that returns no program. They measure different things and never share a column.
- **A test set is used up by looking at it.** Every decision made after seeing test results fits the system to them. So everything is fixed first, and the run happens once.

## Written down before the first run

**What we expect**

| Step | Expectation |
| --- | --- |
| 1 → 2: the page has to be found | A large loss, because the right page is often not among three |
| 2 → 3: hybrid instead of semantic | A small gain, as in Phase 8 |
| 3 → 4: our engine instead of the model | A loss of 2 to 4 points, as with the page given |
| 4 → 5: second plan | A gain of about one point |
| 5 → 6: reranking | A gain of one to two points |

**How the final system is chosen.** Experiments 1 to 3 let the model calculate, which rule 1 forbids in the product. So only 4, 5 and 6 can be chosen. Experiment 6 is today's product and stays, unless 4 or 5 is clearly better, which means that the 95% interval of the difference excludes zero.

## Design

| File | Content |
| --- | --- |
| `prompts/baseline_pages.v1.md`, `evaluation/baseline.py` | The model answers by itself from three pages |
| `workflow/find.py`, `workflow/graph.py` | The search method and the number of plans can be set. The product keeps its values |
| `workflow/answer.py` | `Answer.program`, so a run can store it |
| `evaluation/finqa_format.py` | Writes our program in FinQA's form |
| `evaluation/experiment.py`, `scripts/evaluate.py` | The new systems, the pages read and the program of each question, the official scores, and `--final-test` |
| `evaluation/failures.py`, `scripts/failures.py` | One main cause for each failure, and the notes of the review |
| `docs/evaluation-report.md` | The result of the phase |

Searches run first and the exact price is known before the first question is asked.

**Programs in FinQA's form.** The official script knows no units. So our numbers are written as printed, without currency and scale, and it calculates with them as it does with its own programs. A looked-up number becomes `multiply(number, const_1)`, because FinQA has no program without a step. That can match the result and hardly ever the gold program.

**Main cause of a failure.** Code assigns the first that applies: API failure, missed retrieval, wrong abstention, invalid program, scale, sign, wrong evidence, wrong operation, wrong operand order. What is left is `other`. The review of at least 50 failures can overrule it, also with `unit` and `annotation problem`, which code cannot see. Claude does the review, and the owner checks 10.

**Which failures are read.** 60, picked by the hash of their key, so nobody chooses them: 15 of the missed retrievals and 45 of the rest.

## Risks

| Risk | Answer |
| --- | --- |
| The test run is started by accident | It needs `--final-test`, a price approval and clean code, and stops if a complete result exists |
| The chosen system is tuned on the failures afterwards | Findings become proposals for later phases. The system of this phase does not change after the experiments |
| The reviewer is a language model, like the system under review | The notes quote the page and the gold program, and the owner checks 10 |

## Cost

About $0.65 for experiments 2 to 5 and $0.45 on test, both approved. Repeating a run is free.
