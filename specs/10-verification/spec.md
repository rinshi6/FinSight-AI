# Phase 10: Verification and citations

**Status:** Done on 1 January 2027. Approved in advance by the owner, not yet reviewed · **Requirements:** FR-08, NFR-02, NFR-09, `POST /verify` of FR-11 · **Constitution:** 1 to 10, 15

## Why

The engine refuses a wrong citation, but nobody checks the engine, and nobody compares the calculation with the question. A program that takes 2012 for a question about 2017 looks perfectly normal today.

## Verified facts

Measured on FinQA's own correct programs in train, and on our 805 stored answers for dev ([run](../../evaluation/results/graph.v2-gpt-6-luna-low-883.json)).

| Fact | Consequence |
| --- | --- |
| Simple rules for years, direction and shares flag 8% of FinQA's correct programs | They can warn, but must not reject |
| First versions of these rules flag 59 of our answers, and 35 of those are right | Rejecting them would lose more right answers than wrong ones |
| In 180 subtractions and 120 growth rates with clear years, the model never swapped the years and never used the wrong base | The checks are insurance. They will not raise accuracy much |
| For 5 of 8 answers, changing the result to the unit named in the question ("in millions") makes it right. No right answer becomes wrong | The code should do it |
| FinQA has no question without an answer on its page | To test abstention, we must take the evidence away ourselves |

## What the user gets

1. **Hard checks.** Every cited number is read again from the text of its source, and the result is calculated a second time by separate code. If one fails, the answer is refused, and the model may plan once more, as in Phase 9.
2. **Question checks.** The years, the direction of a change, the size of a share and the kind of the result are compared with the question. If one fails, the answer stays, with a clear warning.
3. **The unit that was asked for.** "In millions" gives a result in millions, if the page states its scale.
4. `POST /verify` runs the same checks on a given program, and can compare the result with a number from a report.

## Acceptance criteria

| ID | Criterion | Proof |
| --- | --- | --- |
| AC-1 | Every cited value is read again from its source and matches, and a changed source is refused | Tests, and no failure on all usable gold programs of train and dev |
| AC-2 | A second, separate calculation agrees with the engine | Tests, and no difference on the same programs |
| AC-3 | The seeded errors wrong year, sign, scale, unit and citation are built from gold programs, and the detection rate is reported for each type and split | Generated report and a test that repeats it |
| AC-4 | The share of correct programs and of correct answers that get a warning is reported | The same report, and the stored run |
| AC-5 | Abstention precision is measured with the evidence and without it | Stored runs |
| AC-6 | A result is given in the unit that the question names | Tests and the stored run |
| AC-7 | `/chat` and `/verify` return every check by name, and explain each failed one | API tests |
| AC-8 | At least 90% of the lines in `calculation` and `verification` are tested | `check.py` |

## Choices

- **No `verified` status.** About a quarter of the answers that pass every check are still wrong by FinQA's labels. The word would promise too much, so the status stays `answered`, and `checks` says exactly what was checked.
- **A sixth seeded error, a wrong row,** is added to the report. Code can hardly find it, and the report should show that.
- **No new tables.** The architecture planned `answer`, `calculation_step` and `citation`. The whole answer is already stored as JSON in `query`, and nothing would read the new tables yet.

## Not in this phase

A second model that judges the answer (it costs a call per question, so Phase 13 would have to measure it), and a second plan after a warning.
