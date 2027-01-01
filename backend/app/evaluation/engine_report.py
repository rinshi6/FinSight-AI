"""Runs FinQA's gold programs through the product engine and compares the results.

The benchmark executor ignores units and the engine does not. So this shows two things: that
the engine calculates correctly, and how often its unit rules refuse a program that FinQA
accepts. It says nothing about how well questions are answered.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from itertools import islice, product

from app.calculation.engine import Calculation, calculate
from app.calculation.program import (
    CONSTANTS,
    TABLE_OPERATIONS,
    CalculationError,
    Operand,
    Program,
    Step,
)
from app.evaluation.benchmark import BenchmarkStep, execute, parse
from app.evaluation.labels import Label
from app.normalization.numbers import Number, read_cell
from app.normalization.pages import EvidenceUnit, Page

MOST_READINGS = 100  # the same number can stand in several places with different units


class Outcome(StrEnum):
    SAME = "same result"
    CONVERTED = "same in full units"
    DIFFERENT = "different"
    REFUSED = "refused"
    NOT_COMPARABLE = "operand not on the page exactly"


@dataclass(frozen=True)
class Comparison:
    key: str  # of the question
    outcome: Outcome
    reason: str = ""  # the error code of a refusal


def compare(label: Label, page: Page) -> Comparison:
    """Try each place where the operands stand, and keep the best outcome."""
    steps = parse(label.program)
    places = [_places(step, text, label, page) for step in steps for text in _texts(step)]
    if not all(places):
        return Comparison(label.key, Outcome.NOT_COMPARABLE)
    expected = execute(steps, page.raw.table)
    refusal = ""
    converted = False
    for reading in islice(product(*places), MOST_READINGS):
        program = _program(steps, reading)
        try:
            result = calculate(program, page.evidence)
        except CalculationError as error:
            refusal = refusal or error.code.value
            continue
        if _same(result.value, expected):
            return Comparison(label.key, Outcome.SAME)
        if not _same_in_full_units(steps, reading, result, page):
            return Comparison(label.key, Outcome.DIFFERENT)
        converted = True
    if converted:
        return Comparison(label.key, Outcome.CONVERTED)
    return Comparison(label.key, Outcome.REFUSED, refusal)


def runnable(label: Label, page: Page) -> Program | None:
    """The gold program for our engine, if it runs and gives FinQA's own result."""
    steps = parse(label.program)
    places = [_places(step, text, label, page) for step in steps for text in _texts(step)]
    expected = execute(steps, page.raw.table) if all(places) else None
    for reading in islice(product(*places), MOST_READINGS):
        program = _program(steps, reading)
        try:
            result = calculate(program, page.evidence)
        except CalculationError:
            continue
        if expected is not None and _same(result.value, expected):
            return program
    return None


def _texts(step: BenchmarkStep) -> tuple[str, ...]:
    return (step.first,) if step.op in TABLE_OPERATIONS else (step.first, step.second)


def _places(step: BenchmarkStep, text: str, label: Label, page: Page) -> list[Operand]:
    if step.op in TABLE_OPERATIONS:
        rows = [unit for unit in page.evidence if unit.cells and unit.cells[0].row_label == text]
        return [Operand(kind="source", source_id=rows[-1].id, raw="")] if rows else []
    if text.startswith("#"):
        return [Operand(kind="step", raw=text)]
    if text.startswith("const_"):
        raw = text.removeprefix("const_").replace("m1", "-1")
        return [Operand(kind="constant", raw=raw)] if Decimal(raw) in CONSTANTS else []
    wanted = read_cell(text)
    if not isinstance(wanted, Number):
        return []
    marked = [unit for unit in page.evidence if unit.id.partition("#")[2] in label.gold_inds]
    return _matching(wanted, marked) or _matching(wanted, page.evidence)


def _matching(wanted: Number, units: Iterable[EvidenceUnit]) -> list[Operand]:
    found: dict[tuple[object, ...], Operand] = {}
    for unit in units:
        numbers = (
            [(cell.id, cell.value) for cell in unit.cells if cell.value]
            if unit.cells
            else [(unit.id, number) for number in unit.numbers]
        )
        for source_id, number in numbers:
            if (number.value, number.is_percent) == (wanted.value, wanted.is_percent):
                # Places with the same units would give the same result.
                key = (number.currency, number.unit_multiplier)
                found.setdefault(key, Operand(kind="source", source_id=source_id, raw=number.raw))
    return list(found.values())


def _program(steps: Iterable[BenchmarkStep], operands: Iterable[Operand]) -> Program:
    remaining = iter(operands)
    typed = [Step(op=step.op, args=[next(remaining) for _ in _texts(step)]) for step in steps]
    return Program(steps=typed, result_kind="boolean" if typed[-1].op == "greater" else "number")


def _same(value: Decimal | bool, expected: float | str) -> bool:
    if isinstance(value, bool) or isinstance(expected, str):
        return value is (expected == "yes")
    # Floats keep about 15 digits, so large results need a relative margin.
    return abs(value - Decimal(expected)) <= max(Decimal("0.00001"), abs(value) * Decimal("1e-12"))


def _same_in_full_units(
    steps: Iterable[BenchmarkStep], reading: Iterable[Operand], result: Calculation, page: Page
) -> bool:
    """Run the benchmark again with 54.2 million written as 54200000.

    When the engine converts units, its result differs from FinQA's on purpose. This shows
    that the conversion, and nothing else, is the difference.
    """
    if isinstance(result.value, bool):
        return False
    cited = {(c.source_id, c.raw): c for c in result.citations}
    remaining = iter(reading)
    written_out = []
    for step in steps:
        texts = []
        for text in _texts(step):
            operand = next(remaining)
            citation = cited.get((operand.source_id or "", operand.raw))
            if citation:
                text = str(citation.value * (citation.unit_multiplier or 1))
            texts.append(text)
        written_out.append(BenchmarkStep(step.op, texts[0], texts[-1]))
    expected = Decimal(execute(written_out, page.raw.table, places=30))
    actual = result.value * (result.unit_multiplier or 1)
    return abs(actual - expected) <= abs(actual) * Decimal("1e-9")


def to_markdown(results: Mapping[str, list[Comparison]]) -> str:
    """The report stored in docs/engine-report.md."""
    lines = [
        "# Engine and benchmark compared",
        "",
        "Generated by `uv run python scripts/dataset.py`. Do not edit it by hand.",
        "",
        "Every gold program of train and dev runs twice: by the official rules, which ignore",
        "units, and in the product engine, which checks them. This tests our calculator. It says",
        "nothing about how well questions are answered.",
        "",
        "**Same in full units:** the engine converted units, for example to divide thousands by",
        "millions, and FinQA did not. The benchmark gives the engine's result when every number is",
        "written out in full.",
        "",
        f"| Split | Programs | {' | '.join(o.value.capitalize() for o in Outcome)} |",
        f"| --- | --- | {' | '.join('---' for _ in Outcome)} |",
    ]
    for split, comparisons in results.items():
        count = Counter(c.outcome for c in comparisons)
        cells = (split, len(comparisons), *(count[o] for o in Outcome))
        lines.append(f"| {' | '.join(map(str, cells))} |")
    everything = [c for comparisons in results.values() for c in comparisons]
    reasons = Counter(c.reason for c in everything if c.outcome is Outcome.REFUSED)
    lines += ["", "## Why programs were refused", "", "| Reason | Programs |", "| --- | --- |"]
    lines += [f"| `{reason}` | {n} |" for reason, n in sorted(reasons.items(), key=_by_size)]
    for outcome in (Outcome.CONVERTED, Outcome.DIFFERENT):
        found = [c.key for c in everything if c.outcome is outcome]
        lines += ["", f"## {outcome.value.capitalize()} ({len(found)})", ""]
        lines += [f"- {key}" for key in found] or ["None."]
    return "\n".join(lines) + "\n"


def _by_size(item: tuple[str, int]) -> tuple[int, str]:
    return -item[1], item[0]
