# Phase 13: Evaluation and error analysis

**Status:** Done, approved on 1 January 2027 · **Requirements:** the six experiments of the MVP · **Constitution:** 2, 7 to 10, 15

Phase 13 comes before 11 and 12, because it completes the MVP, and because its results decide what the later phases build on.

## Why

We know that our system is 2.5 points behind the model alone when the page is given. We do not know yet which part of the system helps when the page has to be found, or why 290 dev questions fail.

## Verified facts

From the stored runs of [the baseline](../../evaluation/results/baseline_answer.v1-gpt-6-luna-low-883.json) and [the graph](../../evaluation/results/graph.v3-gpt-6-luna-low-883.json) on 883 dev questions:

| Fact | Consequence |
| --- | --- |
| The graph misses 290 questions, and the baseline misses 239 of those too | Most failures do not come from our calculator |
| In 153 of these 239, both give the same value | Same model, so not independent, but it suggests unclear questions or labels. The review must separate these from real errors |
| In 123 of the 290, all labelled evidence was used | Then the operation, sign, scale or label is the cause, not the search |
| At least one of the two is right on 644 questions | Combining them could give at most 72.9%, so a large jump is not hidden there |
| Experts reach 91.16% and FinQANet 61.24% execution accuracy on test | Shown as a reference only. Our answer match is another metric |

## The six experiments

The system has to find the page itself, because that is the real task. All read the same number of pages. Each step changes one thing.

| # | Search | Who calculates | Second plan and checks |
| --- | --- | --- | --- |
| 1 | None: the right page is given | The model | No |
| 2 | Semantic | The model | No |
| 3 | Hybrid | The model | No |
| 4 | Hybrid | Our engine | No |
| 5 | Hybrid | Our engine | Yes |
| 6 | Reranked | Our engine | Yes |

Experiment 1 is stored, and experiment 6 is the full search run.

## Acceptance criteria

| ID | Criterion | Proof |
| --- | --- | --- |
| AC-1 | All six experiments are stored for 883 dev questions, with 95% intervals, and by steps and evidence | Stored runs |
| AC-2 | Each step is compared with the one before by a paired 95% interval | Stored runs and a test |
| AC-3 | Every failure of the chosen system has one main cause | Stored list and a test that none is missing |
| AC-4 | At least 50 failures are read one by one, with the page, and the notes are stored | Stored notes. The owner checks 10 of them |
| AC-5 | Official execution and program accuracy are given for the experiments that produce programs, apart from our own metric | Official script, unchanged |
| AC-6 | The chosen system runs once on test, after everything else is fixed | Stored run |
| AC-7 | The report names the contamination caveat and the reference scores | Report |

## Owner decisions

Approved on 1 January 2027: both costs below.

1. **Cost on dev.** Experiments 2 to 5 cost about $0.65 together. Each one alone is below $0.25, but together they are one decision.
2. **Cost on test.** About $0.33 for the chosen system with its own search, and about $0.12 for the baseline next to it. This run happens once and cannot be repeated after changes.
