# Phase 9 verification

Checked on 1 January 2027 on Windows 11 with Python 3.12. The final runs name commits `5ea7bdf`, `3f9339b` and `b5e252a`.

| ID | Criterion | Proof | Result |
| --- | --- | --- | --- |
| AC-1 | One planning call for a good plan, never more than two | `test_graph.py`. In the stored run, 837 questions made one call and 46 made two | Pass |
| AC-2 | A refused plan is planned again once, with the reason | `test_graph.py` | Pass |
| AC-3 | No second plan after 30 seconds or without budget, and the first result stands | `test_graph.py` | Pass |
| AC-4 | Retries and time limit of one call | `test_gateway.py`, run again | Pass |
| AC-5 | Three pages without a document ID, pages named, filters | `test_graph.py`, `test_chat_api.py`, and five questions to the running service | Pass |
| AC-6 | Two companies are never mixed | `test_graph.py` | Pass |
| AC-7 | Graph against plain on 883 questions | [Graph](../../evaluation/results/graph.v2-gpt-6-luna-low-883.json), [plain](../../evaluation/results/plain.v2-gpt-6-luna-low-883.json): the graph is 0.9 points better (0.3 to 1.6) | Pass |
| AC-8 | The whole way, with search | [Stored run](../../evaluation/results/search.v2-gpt-6-luna-low-100.json) on the 100-question sample | Pass, on 100 questions |
| AC-9 | Every call is recorded with its price | `test_chat_api.py`, `test_graph.py` | Pass |
| AC-10 | Scale within one column | `test_engine.py`, and [0 different results](../../docs/engine-report.md) on 7,134 programs | Pass |
| AC-11 | Harmless words | `test_engine.py` | Pass |

Constitution rules 1 to 10 were checked against the code. The label ban, the ban on running generated code and the stored scores have tests, and the scores of every stored run are recalculated from the real labels.

## Results on dev

Answer match is our own metric. The right page is given, except in the last row.

| System | Correct | 95% interval | No answer | Right when it answers |
| --- | --- | --- | --- | --- |
| Baseline: the model calculates by itself | 69.7% | 66.5 to 72.6 | 47 | 73.6% of 836 |
| Plain: one plan, our engine calculates | 65.7% | 62.5 to 68.7 | 99 | 74.0% of 784 |
| Graph: a refused plan may be corrected once | 66.6% | 63.4 to 69.6 | 78 | 73.0% of 805 |
| Search: as graph, finds the page itself | 39% of 100 | 30.0 to 48.8 | | |

**Paired differences on the same 883 questions, in points**

| | Difference | Newly right | Newly wrong |
| --- | --- | --- | --- |
| Graph minus plain | +0.9 (0.3 to 1.6) | 8 | 0 |
| Graph minus baseline | -3.1 (-5.1 to -1.0) | 29 | 56 |
| Plain, after minus before AC-10 and AC-11 | +1.7 (0.9 to 2.6) | 15 | 0 |

- **The second plan helps, and costs little.** It turned 21 refusals into answers: 8 right and 13 wrong. So it also produces some wrong answers where the system had said that it does not know.
- **Our system is still worse than the model alone.** It gives no answer 31 times more often. When they do answer, both are right about equally often. So showing the calculation costs about 3 points at the moment, and does not yet make answers more accurate.
- **Known reasons for misses:** the value is right but in the unit of the page and not the one the question asks for, units that the engine refuses, such as "40 cents", header rows that hold data, and a model that gives up too early.
- **With search, the page decides.** For 39 of the 100 questions the right page was not among the three that were read. Of the other 61, 38 were answered correctly.

Phase 10 adds the checks, and Phase 13 sorts all failures and works on this gap.

## Known limits

- The search run has 100 questions, because 883 would cost about $0.25, the limit for a run without approval. Its interval is wide.
- AC-10 and AC-11 came from reading dev failures, so their gain may be a little too high. Only the test run at the end can show it.
- Many FinQA questions do not name their company, so the result with search is a lower bound.
- Spec and plan were approved in advance, so the owner's review is still open.
