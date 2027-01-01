# Phase 13 verification

Checked on 1 January 2027 on Windows 11 with Python 3.12. The results are in the [evaluation report](../../docs/evaluation-report.md).

| ID | Criterion | Proof | Result |
| --- | --- | --- | --- |
| AC-1 | Six experiments on 883 dev questions, with intervals, by steps and evidence | Six stored runs, each with all 883 questions. `test_stored_results.py` recomputes the totals from the predictions | Pass |
| AC-2 | Each step compared with the one before | The same test file recomputes the five paired intervals, and checks that only the steps that change the search read other pages | Pass |
| AC-3 | Every failure has one main cause | [516 failures](../../evaluation/failures/search.v4-gpt-6-luna-low-883.jsonl), and a test that none is missing | Pass |
| AC-4 | At least 50 failures read with the page | [60 notes](../../evaluation/failures/search.v4-gpt-6-luna-low-883.notes.jsonl). Claude read them. **The owner's check of 10 is open** | Pass, check open |
| AC-5 | Official scores, apart from our own metric | Experiments 4, 5, 6 and the test run. The unchanged script scores dev's gold programs, run through our engine and our format, at more than 99% execution accuracy (`test_official.py`) | Pass |
| AC-6 | One run on test, after everything else was fixed | [Chosen system](../../evaluation/results/test/search.v4-gpt-6-luna-low-1147.json) and [baseline](../../evaluation/results/test/baseline_answer.v1-gpt-6-luna-low-1147.json), all 1,147 questions, no failed call. A second run is refused | Pass |
| AC-7 | Contamination caveat and reference scores | [Limits](../../docs/evaluation-report.md#limits) and [official scores](../../docs/evaluation-report.md#official-finqa-scores) | Pass |

## Order of events

The commits show that nothing was tuned on test: the rule for the choice came before the experiments, and the code, the failures and the notes were committed (`f80e976`) before the test run. Since then, only tests and documents have changed.

## Constitution

Rules 1, 2 and 7 to 10 were checked against the new code. Rules 3 to 6 are about the engine, which this phase did not change, and its tests pass.

- **Rule 1:** in experiments 1 to 3 the model calculates. They are for measuring only, and the product cannot use them.
- **Rule 2:** the systems get the question and the pages. Labels are read after all answers are in.
- **Rule 8:** every run has as many predictions as questions.
- **Rule 9:** test was run once. Its wrong answers were counted and not read.

18 deliberate mistakes were put into a copy of the new code. The tests noticed 15. Two gaps now have a test: full runs need committed code, and the search method must reach the search. The third only changes the order in which failures are shown.

## Changed on the way

- The architecture planned `POST /evaluations/run` and `GET /evaluations/results`. Experiments run with a command instead, because the API's login may not read the labels, and a web request should not be able to start a paid run.
- The planned libraries `ragas` and `deepeval` were not needed. Code computes every metric.
- The plan called the file for FinQA's program form `programs.py`. It is `finqa_format.py`.

## Cost

$0.52 for the experiments on dev and $0.45 on test. Approved were about $0.65 and $0.45.

## Known limits

- A language model reviewed a language model. So "the label or the question is wrong" in 19 of 45 cases is a judgement.
- Each experiment ran once, so the intervals do not cover how much the model varies.
- The plan was approved in advance, so the owner's review is still open.
