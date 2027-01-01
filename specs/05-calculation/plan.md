# Plan: Phase 5

**Status:** Approved in advance by the owner on 31 December 2026, not yet reviewed · **Spec:** [spec.md](spec.md)

## Concepts first

**Interpreter.** A program that reads instructions and carries them out. Ours knows ten instructions. The model writes the instructions, and because no instruction can open a file or run Python, a bad program can only be wrong, never dangerous.

**Decimal and float.** A float stores 0.1 as the nearest binary fraction, which is slightly off. A `Decimal` stores it exactly. We calculate with `Decimal`, and use floats only to reproduce the benchmark.

**Dimensional analysis.** Physicists check that metres are never added to seconds. We do the same with dollars, thousands and percentages.

**Property-based test.** Instead of one example, the test states a rule such as "a + b equals b + a", and the `hypothesis` library searches for an input that breaks it.

## Approach

```mermaid
flowchart LR
    formula["Named formula"] --> prog["Program"]
    api["POST /calculate"] --> formula
    api --> prog
    prog --> check["Check structure and references"]
    check --> resolve["Fetch each operand from the evidence"]
    resolve --> units["Combine units"]
    units --> run["Decimal arithmetic"]
    run --> out["Value, steps, citations, limitations"]
    check & resolve & units & run --> err["Typed error"]
```

A **quantity** is a value with its currency and scale. Each operation takes quantities and returns one, so units are checked in the same place as the arithmetic and cannot be forgotten.

| Operation | Scale of the result | Currency of the result |
| --- | --- | --- |
| add, subtract, greater | Both known: the left one's, after exact conversion. Both unknown: unknown. One of each: refused. A constant joins only values without a scale | The one that is printed; two different ones are refused |
| multiply | Product of the known scales | At most one operand may have one |
| divide | Quotient of the known scales. Two unknown scales are assumed to be equal, with a limitation. Since Phase 9, one unknown scale is taken from the other cell of the same column ([decision 21](../../docs/decisions.md)) | Cancels when both have it, or when the scales cancel |
| exp | Only for plain numbers | None |

Currency is often printed only in the first row of a table. A missing symbol therefore means "not printed" and causes no error.

**Structure first.** The first pass checks operations, argument counts, references, constants and that all sources exist. Only then does the second pass calculate. A program with an error in its last step never runs its first.

**Display.** One function turns a result into text: `30%`, `$ 5,829 million`, `1.5x`, `yes`. It is the only place that multiplies by 100.

**Benchmark executor.** It lives in `app.evaluation`, so the existing import ban keeps its rules out of the product.

## Files

| Path | Purpose |
| --- | --- |
| `backend/app/calculation/program.py` | `Operand`, `Step`, `Program`, error codes and `CalculationError` |
| `backend/app/calculation/quantity.py` | Values with units, and the arithmetic on them |
| `backend/app/calculation/engine.py` | Checks a program, fetches its operands and runs it |
| `backend/app/calculation/formulas.py` | The nine formulas and the period check |
| `backend/app/calculation/display.py` | Results as text |
| `backend/app/evaluation/benchmark.py` | Parser, formatter and executor with official semantics |
| `backend/app/evaluation/engine_report.py` | Compares both executors on train and dev |
| `backend/app/api/calculate.py` | The endpoint |

Changed: `main.py`, `documents.py`, `pyproject.toml`, `uv.lock`, `scripts/check.py`, `scripts/dataset.py`, `README.md`.

## Interfaces

```python
class Operand(BaseModel):
    kind: Literal["source", "constant", "step"]
    raw: str  # "5829", "100" or "#0"
    source_id: str | None = None


class Step(BaseModel):
    op: str  # checked by the engine, so that an unknown one gets a typed error
    args: list[Operand]


class Program(BaseModel):
    steps: list[Step]
    result_kind: Literal["number", "ratio", "boolean"]


def calculate(program: Program, evidence: Iterable[EvidenceUnit]) -> Calculation: ...


def calculate_formula(
    name: str, inputs: Mapping[str, Operand], evidence: Iterable[EvidenceUnit]
) -> Calculation: ...


# app.evaluation.benchmark
def parse(text: str) -> tuple[BenchmarkStep, ...]: ...
def format_program(steps: Iterable[BenchmarkStep]) -> str: ...
def execute(steps: Iterable[BenchmarkStep], table: Table) -> float | str: ...
```

`Calculation` holds the value, kind, currency, scale, formula, step results, citations, limitations and display text.

## Alternatives rejected

| Option | Why not |
| --- | --- |
| Let the model write Python in a sandbox | Rule 5 of the constitution, and no operand could be traced |
| SymPy for the arithmetic | Its text parsing runs code, and ten operations do not need it |
| A units library such as Pint | It knows metres and kilograms, not "in millions" with an unknown scale. Our rules fit in one small file |
| Convert everything to single dollars at once | An unknown scale cannot be converted, and `5,829 million` is how the page prints it |
| One executor with a "benchmark mode" | A flag set wrongly would switch off the unit checks for users |

## Dependencies

| Package and version | Why | Licence | Checked against |
| --- | --- | --- | --- |
| hypothesis 6.179.0, tests only | Searches for inputs that break a rule. Replaces hand-written random tests, which cannot shrink a failure to its simplest form | MPL-2.0 | PyPI on 31 December 2026; needs Python 3.11 or later |

MPL-2.0 asks for changes to hypothesis itself to be shared. We only use it and do not ship it, so the MIT licence of this project is unaffected. `pytest-cov` is already installed.

## Test strategy

| Criterion | Proof |
| --- | --- |
| AC-1 | `test_benchmark_on_real_files.py`: all three labelled splits |
| AC-2 | `test_engine.py`: one test per code, and one that fails if a code has none |
| AC-3 | `test_calculation_properties.py`: text survives parsing and formatting; `add` ignores order; subtracting what was added gives the start value; any random program gives a finite result or a `CalculationError`, never another exception |
| AC-4 | `test_no_code_execution.py`: reads the syntax tree of every Python file in `backend/app` and `scripts`, and proves on a sample that it can find each name |
| AC-5 | `test_engine_on_real_files.py`, and `docs/engine-report.md` |
| AC-6 | `test_formulas.py`: values worked out by hand |
| AC-7, AC-9 | `test_calculate_api.py` and `test_documents_api.py` |
| AC-8 | `check.py` runs the tests with a limit of 90% for the two parts |

Edge cases: zero and negative denominators, brackets, percentages, one-step programs, a row with a dash, a repeated row label, a sentence with the same number twice, and huge powers.

## API cost

None.

## Constitution check

- **Rule 1 and 5:** the engine is the only place that calculates, and AC-4 proves that no text is executed.
- **Rule 3:** the check in statement 2 of the spec, before anything runs.
- **Rule 4:** only `display.py` multiplies by 100.
- **Rule 6:** a cell without a value stops the calculation.
- **Rule 9:** see the note under the acceptance criteria.
