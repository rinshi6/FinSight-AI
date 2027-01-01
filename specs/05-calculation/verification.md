# Phase 5 verification

Checked on 31 December 2026 at commit `db41d61`, on Windows 11 with Python 3.12.14. Every proof ran again for this record.

| ID | Criterion | Proof | Result |
| --- | --- | --- | --- |
| AC-1 | All 8,281 gold programs match under official semantics | `test_benchmark_on_real_files.py`: 8,281 checked, 0 different | Pass |
| AC-2 | A typed error for every kind of invalid program | `test_engine.py`: 69 tests, one of which fails if an error code has no test | Pass |
| AC-3 | Property-based tests for the parser and the executor | 5 properties in `test_calculation_properties.py` and `test_benchmark.py`. Three of them also ran once with 6,000 examples each | Pass |
| AC-4 | No `eval`, `exec` or similar | `test_no_code_execution.py`: every file in `backend/app` and `scripts` | Pass |
| AC-5 | Engine and benchmark agree on train and dev | `test_engine_on_real_files.py`: 6,284 the same, 41 the same in full units, 0 different. 383 refused and 426 not comparable, listed in the [report](../../docs/engine-report.md) | Pass |
| AC-6 | Nine formulas, with period checks | `test_formulas.py`: 22 tests | Pass |
| AC-7 | `POST /calculate` | `test_calculate_api.py`: 34 tests. All 13 error codes give 422. Also tried on the real service with the README example: 43.5%, in about 20 ms | Pass |
| AC-8 | At least 90% line coverage | 98.27%, and `check.py` fails below 90% | Pass |
| AC-9 | Unknown parameters are refused | `test_every_endpoint_refuses_an_unknown_parameter` goes through all endpoints | Pass |

## Constitution

- **Rules 1 and 5:** arithmetic happens in `calculation/quantity.py`, and nothing runs text as code.
- **Rule 2:** no application file imports `app.evaluation`.
- **Rule 3:** an operand without a source, an approved constant or an earlier step is refused. This also holds for API callers.
- **Rule 4:** only `calculation/display.py` multiplies by 100.
- **Rule 6:** a cell without a value stops the calculation.
- **Rules 7 to 10:** nothing here measures answer quality. AC-1 read the test labels to check the calculator and reported only a count.

## Changed during the work

- AC-5 was made more precise. The engine converts units and the benchmark does not, so 41 results differ on purpose. For these, the benchmark is run again with every number written out in full, and it then agrees.
- The strict parameter rule also applies to `/health`. A monitoring tool that adds its own parameter would get 422.

## Known limits

- The unit and scale rules refuse 5.4% of the gold programs. They did cost right answers, so Phase 9 relaxed two of them ([decision 21](../../docs/decisions.md)).
- The engine checks that a number stands in the cited place. It cannot tell whether that place answers the question. This is Phase 10.
- Spec and plan were approved in advance, so the owner's review is still open.
