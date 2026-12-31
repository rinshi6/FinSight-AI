# Phase 5: Calculation engine

**Status:** Done, 31 December 2026. Approved in advance by the owner, not yet reviewed · **Requirements covered:** FR-04, FR-05, NFR-03, NFR-09, and `POST /calculate` of FR-11

## Goal

A calculation can be written down as a short list of typed steps, checked, and run in Python. The result says which cell or sentence each number came from. A calculation that makes no sense, such as adding a percentage to an amount in dollars, is refused with a clear reason.

This phase costs nothing to run and needs no OpenAI key.

## Verified facts

Checked on 31 December 2026 with a prototype on `data/raw`.

| Fact | Consequence |
| --- | --- |
| The official rules, copied from [evaluate.py](https://github.com/czyssrs/FinQA/blob/0f16e2867befa6840783e58be38c9efb9229d742/code/evaluate/evaluate.py), reproduce `exe_ans` for 8,281 of 8,281 programs | The roadmap criterion is reachable |
| Exact decimal arithmetic gives a different fifth decimal place for 7 of them, such as 0.115625 becoming 0.11563 or 0.11562 | Two executors are needed, as already decided |
| No program has more than 6 steps, and none uses the result of `greater` again | A limit of 20 steps is generous |
| All 9 uses of `exp` have an exponent of at most 10. Some are fractions, such as 1/5 | `exp` needs fractions, so CAGR can be an ordinary program |
| Programs use these constants: -1, 1 to 10, 100, 1,000, 10,000, 100,000, a million and a billion | They form the approved list, plus 11, 12 and 365 for months and days |
| The table operations look rows up by name, and official code uses the last row with that name | Our own engine uses the row's position |
| Under strict unit rules, 204 of the 6,901 train and dev programs without table operations are refused (3.0%) | Strict rules are affordable |
| Many of those 204 are mistakes by the annotators. `add(15235, 7%)` adds 7% to millions of dollars, and `add(#1, const_3), divide(#2, const_2)` is a wrong average | The rules catch real errors |
| For 1,375 programs the page states no scale for either number of a ratio | This must be allowed, with a note |
| FastAPI ignores unknown query parameters, but a parameter model can refuse them | `?year=2009` can get a clear error |

## Behaviour

### Programs

1. A program is a list of 1 to 20 steps and the kind of its result: `number`, `ratio` or `boolean`. The ten operations are `add`, `subtract`, `multiply`, `divide`, `exp`, `greater`, `table_sum`, `table_average`, `table_max` and `table_min`.
2. An operand is a cited source, an approved constant or an earlier step (`#0`). Anything else is refused.
3. A cited source names a cell or a sentence, and repeats the number as printed. If that number is not there, the program is refused. The engine calculates with the value from the source, including its minus sign, and never with the repeated text.
4. A table operation takes one table row. If any cell in the row has no value, it is refused and the cell is named.
5. The whole program is checked before the first step runs.
6. Results are exact decimals. Nothing is rounded before display.

### Units

7. Adding, subtracting and comparing need matching units. Two known scales, such as thousands and millions, are converted exactly. A known and an unknown scale are refused, and so are two different currencies.
8. Multiplying and dividing combine units: dollars in millions divided by dollars in millions gives a plain ratio.
9. When the page does not state a scale, the calculation can still run, and the result says so under `limitations`.
10. A conversion that the engine already does is refused as a scale error: a final ×100 on a ratio, ×100 or ÷100 on a value printed as a percentage, and ×1,000 or more on a value with a known scale.

### Errors

11. Each error has a code, a message, and the number of the step:

| Code | When |
| --- | --- |
| `unknown_operation` | The operation is not one of the ten |
| `invalid_arguments` | Wrong number or kind of operands |
| `bad_reference` | A step refers to itself, a later step, or a yes/no result |
| `missing_operand` | The source does not exist, or the cell has no value |
| `operand_mismatch` | The source holds a different number, or several that fit |
| `constant_not_approved` | The constant is not on the list |
| `unit_mismatch`, `currency_mismatch` | See statements 7 and 8 |
| `scale_error` | See statement 10 |
| `period_mismatch` | Named formulas only, see statement 13 |
| `division_by_zero`, `not_a_number` | No finite, real result, or an exponent beyond ±100 |
| `wrong_result_kind` | For example a `boolean` that does not end with `greater` |

### Named formulas

12. These are available by name: `growth`, `cagr`, `gross_margin`, `operating_margin`, `net_margin`, `current_ratio`, `debt_to_equity`, `return_on_assets` and `return_on_equity`. Each is turned into an ordinary program, so all rules above apply.
13. `growth` and `cagr` need two different periods, in the right order. The others need one shared period. The period is the year in the column label, or in the row label if the column has none. If it cannot be told, the result says so under `limitations`.
14. Growth from a negative starting value is calculated, with a limitation that explains why it is hard to interpret.

### API

15. `POST /api/v1/calculate` takes a program, or the name of a formula with its inputs, and returns the exact value as text, a display text, the formula, each step's result, the citations and the limitations.
16. A refused calculation returns 422 in the usual error format, with the code from the table.
17. Every endpoint refuses parameters and fields that it does not know. This also changes `GET /documents`, where `?year=2009` used to return the full list.

### Benchmark

18. A separate executor follows the official script: binary floats, numbers as printed, no unit checks, the last of several rows with the same name, five decimal places. Application code cannot import it.

## Acceptance criteria

AC-1 to AC-4 come from the roadmap.

| ID | Criterion | Proof |
| --- | --- | --- |
| AC-1 | All 8,281 gold programs match `exe_ans` under official semantics | Dataset test |
| AC-2 | Invalid programs return a typed error for division by zero, bad references, unknown operations, and unit or currency mismatch. Every code in the table has a test | Unit tests |
| AC-3 | Property-based tests cover the parser and the executor | `hypothesis` tests |
| AC-4 | A code scan finds no `eval` or `exec`, and also no `compile`, `sympify` or `parse_expr`, in the application and the scripts | Unit test over the syntax tree |
| AC-5 | On train and dev, the engine and the benchmark executor agree within 0.00001 whenever the engine accepts a gold program whose operands are found exactly. Where the engine converted units, the two agree once every number is written out in full. The share it refuses is recorded by reason | Dataset test and a generated report |
| AC-6 | All nine formulas give hand-checked results, and mixed periods are refused | Unit tests |
| AC-7 | `POST /calculate` runs a program and a formula on stored evidence, returns decimals as text, and maps every error code to 422 | Integration test |
| AC-8 | Line coverage of `app/calculation` and of the benchmark executor is at least 90% | Coverage limit in `check.py` |
| AC-9 | An unknown query parameter or body field is refused with 422 | Integration test |

AC-1 reads the test labels. It checks the calculator against stored results, prints only counts, and changes nothing about how questions are answered, so rule 9 of the constitution holds.

## Out of scope

- Choosing the operands, which is the model's job (Phase 8 onwards)
- Checking that an operand answers the question, and retrying (Phase 10)
- More formulas, such as those that need a full balance sheet (Phase 11)
- Program accuracy, which compares two programs (Phase 6)

## Choices made

- **A dropped minus sign is an error.** Gold programs drop signs 415 times, but silently changing a sign is exactly the mistake this project exists to prevent. The message shows the value from the source, and a program can multiply by -1 on purpose. **Cost:** some extra retries.
- **A known and an unknown scale do not mix.** Treating the unknown one as equal would be a guess that can be wrong by 1,000 times. **Cost:** all unit and scale rules together refuse 5.4% of the gold programs, as the [engine report](../../docs/engine-report.md) shows. Some of those are mistakes in the programs, and some are conversions by hand that the engine does itself.
- **No numbers typed in by the caller.** `POST /calculate` accepts only evidence and constants, because rule 3 of the constitution has no exception for people.

## Open questions

None that block the work. The owner can still change any choice above when reviewing.
