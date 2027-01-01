# Phase 10 verification

Checked on 1 January 2027 on Windows 11 with Python 3.12.

| ID | Criterion | Proof | Result |
| --- | --- | --- | --- |
| AC-1 | Cited values are read again from their sources | `test_checks.py`, and no failure on 6,286 correct programs in `test_checks_on_real_files.py` | Pass |
| AC-2 | A second calculation agrees | The same tests | Pass |
| AC-3 | Seeded errors with a detection rate for each type | [Report](../../docs/verification-report.md), repeated by a test | Pass |
| AC-4 | False alarms on correct programs and correct answers | The same report, and the [stored run](../../evaluation/results/graph.v3-gpt-6-luna-low-883.json) | Pass |
| AC-5 | Abstention precision | Stored runs [with](../../evaluation/results/graph.v3-gpt-6-luna-low-100.json) and [without](../../evaluation/results/missing.v3-gpt-6-luna-low-100.json) the evidence | Pass |
| AC-6 | The result is in the unit that the question names | `test_answer.py`, and 5 more right answers in the stored run | Pass |
| AC-7 | Every check by name, with an explanation | `test_chat_api.py`, `test_verify_api.py`, and four requests to the app with the real database | Pass |
| AC-8 | At least 90% line coverage | `check.py`: 99% for calculation, verification and the benchmark executor | Pass |

Constitution rules 1 to 10 were checked against the code. 23 deliberate mistakes in copies of the new code were all noticed by the tests.

## Results

**Seeded errors in dev**

| Error | Noticed | By |
| --- | --- | --- |
| Wrong citation | 100% of 521 | Engine |
| Wrong unit | 77% of 30 | Engine |
| Wrong scale | 73% of 720 | Engine |
| Wrong year | 56% of 261 | Warning |
| Wrong sign | 47% of 307 | Warning |
| Wrong row | 19% of 504 | Mostly a warning |

6.9% of the correct programs in dev get a warning.

**Our answers on 883 dev questions**

| | Answers | Right |
| --- | --- | --- |
| With a warning | 23 | 8 (35%) |
| Without a warning | 782 | 585 (75%) |
| All | 805 | 593 (74%) |

With 593 right answers the graph reaches 67.2% (64.0 to 70.2), after 66.6% in Phase 9. It is still 2.5 points below the baseline (0.6 to 4.4).

**Giving no answer, on the 100-question sample**

| | No answer | Right | Wrong |
| --- | --- | --- | --- |
| With the evidence | 9 | 71 | 20 |
| Labelled evidence taken away | 78 | 13 | 9 |

- **Abstention precision is 90%:** 78 of the 87 times without an answer, the evidence was really missing. This holds for a mix of half and half. With more answerable questions it is lower.
- The 13 right answers without the labelled evidence used the same fact from another place on the page.
- On all 883 questions, the evidence is always there, so each of the 78 abstentions is avoidable. The baseline answers 24 of them correctly.

**Correct answers wrongly rejected:** the new hard checks rejected none. The engine refuses 20 questions even after a second plan, and the baseline gets 11 of those right. 8 right answers carry a warning.

## What this means

The checks prove that the numbers are on the page and the arithmetic is right. They rarely notice that the wrong line was chosen, and a quarter of the answers without a warning are still wrong by FinQA's labels. So the API does not call an answer `verified`.

## Known limits

- The seeded errors are invented, and the model makes other mistakes. No answer in the stored run had a swapped year.
- The rules were written with dev answers in view, so new questions may show lower numbers.
- Reading a source again uses the same number reader as before. It notices changed data, but not a mistake in that reader.
- A value with an unknown scale divided by one with a known scale keeps a strange unit, such as "0.0000117". It happened in 5 of 5,504 train programs, and the answer names the missing scale.
- Spec and plan were approved in advance, so the owner's review is still open.
