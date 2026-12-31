# Phase 6 verification

Checked on 31 December 2026 at commit `a49348d`, on Windows 11 with Python 3.12.14. Every proof ran again for this record. The full run of the experiment was made at commit `08a6bc7`.

| ID | Criterion | Proof | Result |
| --- | --- | --- | --- |
| AC-1 | Models and prices checked on the day | [Official price page](https://developers.openai.com/api/docs/pricing) read again: `gpt-6-luna` costs $0.10, $0.01 cached, $0.125 cache write and $0.50 output, and half of that on Flex. The same as in `llm/prices.py` | Pass |
| AC-2 | One prediction for each of the 883 dev questions | [Stored run](../../evaluation/results/baseline_answer.v1-gpt-6-luna-low-883.json). `test_stored_results.py` recalculates the totals, and `test_stored_scores.py` judges all 883 again from the labels | Pass |
| AC-3 | Official script and wrapper agree | `test_official.py`: both give 0.7000 and 0.6876 | Pass |
| AC-4 | Every call is recorded | `test_gateway.py`: 37 tests, one or more per outcome. `test_chat_api.py` and `test_experiment_store.py`: the rows in the database | Pass |
| AC-5 | Tests make no API calls | `test_network_guard.py`: a test that looks up an outside address fails, even if the code hides the error | Pass |
| AC-6 | A repeated run costs nothing | The full run again: 883 of 883 from the cache, $0, and the same category for every question | Pass |
| AC-7 | A question over budget is stopped before the call | `test_a_call_that_could_exceed_the_budget_is_never_made`, and the same for parallel calls and for a whole run | Pass |
| AC-8 | `POST /chat` answers with citations, or abstains | `test_chat_api.py`: 18 tests. On the real service: 24 different questions, with cited values, and an abstention for each of the three that the page cannot answer | Pass |
| AC-9 | The key is never written down | A unit test for logs, errors and cache. A search of 905 real files (cache, results and service log), the four new database tables and Git found nothing | Pass |
| AC-10 | Only allowlisted fields reach the model | `test_no_label_reaches_the_model`, with planted labels | Pass |
| AC-11 | 95th percentile of latency at most 15 s | 4.2 s on the 100 questions at the standard tier, median 1.3 s | Pass |

## Result of Experiment 1

The model sees the right page and calculates by itself. Answer match is **our own metric**, not an official FinQA score.

| Group | Correct | Questions | Share |
| --- | --- | --- | --- |
| **All** | **615** | **883** | **69.7%** (95% interval 66.5% to 72.6%) |
| 1 step | 377 | 523 | 72.1% |
| 2 steps | 203 | 287 | 70.7% |
| 3 or more steps | 35 | 73 | 47.9% |
| Evidence in the table | 416 | 542 | 76.8% |
| Evidence in the text | 121 | 198 | 61.1% |
| Evidence in both | 78 | 143 | 54.5% |

Of the 268 misses, 177 are wrong values, 47 have no answer, 26 are wrong only in scale and 18 only in sign.

- FinQA has been public since 2021, so the model may have seen these questions.
- These are dev questions with the right page given. Published FinQA scores are official metrics on test, so they cannot be compared with this.
- Some misses are mistakes in FinQA. In the 100-question sample, one gold program is `divide(0, 80.9)`. They count as wrong anyway.

## Cost

$0.106 in total: $0.099 for the experiment, and less than one cent for questions to `/chat`. No run came near the $0.25 limit.

## Constitution

- **Rule 1:** `/chat` returns only values from the engine. A number in the model's own words is dropped. The baseline calculates in the model on purpose, and only `scripts/evaluate.py` can run it.
- **Rule 2:** the application cannot import `app.evaluation`, and the API's login can add records but reads neither them nor any label.
- **Rules 3 and 6:** an answer without a cited source is impossible, and an abstention says what is missing.
- **Rule 4:** a percentage from the baseline is divided by 100 before scoring.
- **Rule 5:** nothing runs text from the model. The official script only gives SymPy names that it made up.
- **Rules 7 and 8:** the result names its run, commit, settings, checksum and prices. A failed question stays in the count.
- **Rule 9:** the command has no option for test.
- **Rule 10:** no official score is given for Experiment 1.

## Changed during the work

- Two equal questions at the same moment were both paid for, and on Windows they could crash while writing the cache. They now take turns. The first full run paid twice for one pair, so the repeat counts 75 fewer output tokens.
- The tests that measure seconds now run after the others in `check.py`. On a busy computer, one took 3.9 seconds against its limit of 3. On its own it takes 2.0. The limit is unchanged.

## Known limits

- **An answer can be cited, calculated and still wrong.** The model may choose the wrong cells or the wrong order. Every answer says so, until Phase 10 checks it.
- `/chat` sometimes abstains although the page has the answer. A later experiment on dev will measure how often.
- OpenAI is winding Flex down. Without it, the full run costs about $0.18.
- Real failures of OpenAI, such as rate limits, are tested only against a local stand-in. None happened in about 900 real calls.
- Spec and plan were approved in advance, so the owner's review is still open.
