"""Checks a finished calculation against its sources and against the question.

The first two are hard: if one fails, the number must not reach the user. The others compare
the calculation with the words of the question. They can be wrong, so they only warn.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from fractions import Fraction
from itertools import chain

from app.calculation.engine import HARMLESS, Calculation, Citation
from app.calculation.program import Operand, Program
from app.normalization.numbers import Number, find_numbers, read_cell
from app.normalization.pages import EvidenceUnit, TableCell

HARD = ("sources", "recalculation")
CLOSE = Fraction(1, 10**9)  # relative; the engine keeps 50 digits, so real differences are larger

YEAR = re.compile(r"(?<![\d.,$])(?:19|20)\d\d(?![\d,]|\.\d)")
SPAN = re.compile(r"\b(?:from|between)\D{0,40}((?:19|20)\d\d)\D{1,40}((?:19|20)\d\d)\b")
# "Due after 2014" or "the five years ended 2017" rightly uses other years than the one it names.
OTHER_TIME = re.compile(
    r"\b(?:after|before|thereafter|next|beyond|future|last|since|prior|previous|cumulative|"
    r"return|years? ended|(?:two|three|four|five|\d+)[- ]years?)\b"
)
DECLINE = re.compile(r"declin|decreas|reduc|drop|fell|fall|lower|loss|less")
SHARE = re.compile(
    r"\b(?:what|which) (?:(?:was|is|were|are) (?:the )?)?"
    r"(?:percentage|percent|portion|proportion) of"
)
CHANGE = re.compile(
    r"chang|grow|incre|return|differ|rose|rise|point|effect|impact|" + DECLINE.pattern
)


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str = ""  # what is wrong, for the user


def verify(
    question: str, program: Program, result: Calculation, evidence: Iterable[EvidenceUnit]
) -> tuple[Check, ...]:
    """All checks, in a fixed order. A looked-up number has a program without steps."""
    units = list(evidence)
    return (
        check_sources(result, units),
        check_recalculation(program, result),
        *check_question(question, program, result, units),
    )


def check_sources(result: Calculation, evidence: Iterable[EvidenceUnit]) -> Check:
    """Read every cited number again from the text of its source, not from the parsed value."""
    units = {unit.id: unit for unit in evidence}
    cells = _cells(units.values())
    for cited in result.citations:
        cell, unit = cells.get(cited.source_id), units.get(cited.source_id)
        if cell:
            again = read_cell(cell.raw)
            numbers = [again] if isinstance(again, Number) else []
            scale = cell.value.unit_multiplier if cell.value else None
        else:
            numbers, scale = find_numbers(unit.text) if unit else [], None
        if not any(_agrees(cited, number, number.unit_multiplier or scale) for number in numbers):
            return Check(
                "sources", False, f"{cited.source_id} does not say {cited.raw} in the cited unit."
            )
    return Check("sources", True)


def _agrees(cited: Citation, number: Number, scale: object) -> bool:
    printed = (number.raw, number.value, number.currency, 1 if number.is_percent else scale)
    return printed == (cited.raw, cited.value, cited.currency, cited.unit_multiplier)


def check_recalculation(program: Program, result: Calculation) -> Check:
    """Calculate again with fractions, and with every number written out in full."""
    steps: list[Fraction | bool] = []
    largest = Fraction(0)
    for step in program.steps:
        if step.op.startswith("table_"):
            row = f"{step.args[0].source_id}_c"
            in_row = [c for c in result.citations if c.source_id.startswith(row)]
            values = [_in_full(c) for c in in_row if c.source_id != f"{row}0"]  # not the label
            again: Fraction | bool = _on_row(step.op, values)
        else:
            a, b = _pair(step.op, step.args, steps, result.citations)
            again = _on_pair(step.op, a, b)
        if not isinstance(again, bool):
            if again.denominator.bit_length() > 4000:  # a repeated square doubles the digits
                again = again.limit_denominator(10**400)
            largest = max(largest, abs(again))
        steps.append(again)
    expected = steps[-1] if steps else _in_full(result.citations[0])
    if isinstance(result.value, bool) or isinstance(expected, bool):
        same = result.value is expected
    else:
        actual = Fraction(result.value) * Fraction(result.unit_multiplier or 1)
        rounding = largest / 10**30  # two long numbers can cancel each other out
        same = abs(actual - expected) <= max(abs(expected) * CLOSE, rounding)
    detail = "" if same else "A second calculation gives a different result."
    return Check("recalculation", same, detail)


def _in_full(cited: Citation) -> Fraction:
    return Fraction(cited.value) * Fraction(cited.unit_multiplier or 1)


def _pair(
    op: str, args: list[Operand], steps: list[Fraction | bool], citations: tuple[Citation, ...]
) -> tuple[Fraction, Fraction]:
    found = [_cited(each, citations) if each.kind == "source" else None for each in args]
    values = [
        _in_full(cited)
        if cited
        else Fraction(steps[int(each.raw[1:])] if each.kind == "step" else each.raw)
        for each, cited in zip(args, found, strict=True)
    ]
    a, b = found
    column = _column(a.source_id) if a else None
    if op == "divide" and a and b and column and column == _column(b.source_id):
        # One scale is missing, and the engine took it from the other cell. So it cancels out.
        if (a.unit_multiplier is None) != (b.unit_multiplier is None):
            return Fraction(a.value), Fraction(b.value)
    return values[0], values[1]


def _cited(operand: Operand, citations: tuple[Citation, ...]) -> Citation:
    """The citation that the engine made for this operand. A sentence can have several."""
    wanted = read_cell(HARMLESS.sub("", operand.raw))

    def fits(cited: Citation) -> bool:
        return (
            isinstance(wanted, Number)
            and wanted.value == cited.value
            and wanted.is_percent == (cited.unit_multiplier == 1)  # only percentages have 1
            and wanted.currency in (None, cited.currency)
            and wanted.unit_multiplier in (None, cited.unit_multiplier)
        )

    same_place = [cited for cited in citations if cited.source_id == operand.source_id]
    return next(filter(fits, same_place), same_place[0])


def _on_row(op: str, values: list[Fraction]) -> Fraction:
    if op == "table_max":
        return max(values)
    if op == "table_min":
        return min(values)
    total = sum(values, Fraction(0))
    return total / len(values) if op == "table_average" else total


def _on_pair(op: str, a: Fraction, b: Fraction) -> Fraction | bool:
    match op:
        case "add":
            return a + b
        case "subtract":
            return a - b
        case "multiply":
            return a * b
        case "divide":
            return a / b
        case "greater":
            return a > b
    if b.denominator == 1 and abs(b) <= 20:
        return Fraction(a**b)
    return Fraction(float(a) ** float(b))


def check_claim(claimed: Number, result: Calculation) -> Check:
    """Whether a number from a report is this result, rounded to the digits that it shows.

    "1 billion" is not accepted for 650 million, because it is more than a tenth away.
    """
    is_ratio = result.result_kind == "ratio"
    same = not isinstance(result.value, bool)
    if claimed.currency:  # a page often prints it only in the first row
        same = same and not is_ratio and result.currency in (None, claimed.currency)
    if claimed.is_percent:
        same = same and is_ratio
    if same:
        value, scale = Fraction(result.value), Fraction(result.unit_multiplier or 1)
        exponent = claimed.value.as_tuple().exponent
        half_digit = Fraction(1, 2) * Fraction(10) ** int(exponent)
        stated = claimed.unit_multiplier
        # Without a scale word, the number may be in the unit of the page or written in full.
        readings = [value * scale / Fraction(stated)] if stated else [value, value * scale]
        same = any(
            abs(each - Fraction(claimed.value)) <= min(half_digit, abs(each) / 10)
            for each in readings
        )
    detail = "" if same else f"The sources give {result.display} and not {claimed.raw}."
    return Check("claimed_number", same, detail)


def check_question(
    question: str, program: Program, result: Calculation, evidence: list[EvidenceUnit]
) -> tuple[Check, ...]:
    """Hints that the calculation does not fit the question."""
    cells = _cells(evidence)
    found = {
        "years": _years_problem(question.lower(), result, evidence, cells),
        "direction": _direction_problem(question.lower(), program, cells),
        "share": _share_problem(question.lower(), result),
        "result_kind": _kind_problem(question.lower(), result),
    }
    return tuple(Check(name, not detail, detail) for name, detail in found.items())


def _cells(evidence: Iterable[EvidenceUnit]) -> dict[str, TableCell]:
    return {cell.id: cell for unit in evidence for cell in unit.cells}


def years_of(cell: TableCell) -> set[int]:
    return _years_in(f"{cell.row_label} {cell.column_label}")


def _years_in(text: str) -> set[int]:
    return {int(year) for year in YEAR.findall(text)}


def _listed(years: Iterable[int]) -> str:
    return ", ".join(map(str, sorted(years)))


def _years_problem(
    question: str,
    result: Calculation,
    evidence: list[EvidenceUnit],
    cells: Mapping[str, TableCell],
) -> str:
    asked = _years_in(question)
    used = [cells[c.source_id] for c in result.citations if c.source_id in cells]
    if not asked or not used or OTHER_TIME.search(question):
        return ""
    for cell in used:
        years = years_of(cell)
        if years and not any(min(asked) - 1 <= year <= max(asked) + 1 for year in years):
            return f"The question is about {_listed(asked)}, but {cell.id} is for {_listed(years)}."
    if len(used) != len(result.citations):
        return ""  # a sentence can name its year in another way
    covered = set(chain.from_iterable(years_of(cell) for cell in used))
    if (span := SPAN.search(question)) and all(years_of(cell) for cell in used):
        ends = {int(span[1]), int(span[2])}
        if missing := ends - covered:
            return f"The question names {_listed(missing)}, but no cited number is for that year."
    places = {_row(cell.id) for cell in used} | {_column(cell.id) for cell in used}
    available = {
        year
        for unit in evidence
        for cell in unit.cells[1:]
        if cell.value and {_row(cell.id), _column(cell.id)} & places
        for year in years_of(cell)
    }
    if unused := (asked - covered) & available:
        return f"The question names {_listed(unused)}, and the calculation does not use that year."
    return ""


def _row(cell_id: str) -> str:
    return cell_id.rpartition("_")[0]


def _column(cell_id: str) -> tuple[str, str] | None:
    """The document and "c2", or None for a sentence."""
    document, _, short = cell_id.partition("#")
    return (document, short.rpartition("_")[2]) if short.startswith("table_") else None


def _direction_problem(question: str, program: Program, cells: Mapping[str, TableCell]) -> str:
    def year(operand: Operand) -> int | None:
        cell = cells.get(operand.source_id or "")
        years = years_of(cell) if cell else set()
        return years.pop() if len(years) == 1 else None

    for step in program.steps:
        if step.op == "subtract":
            a, b = (year(each) for each in step.args)
            if a and b and a < b and not DECLINE.search(question):
                return f"The change is calculated as {a} minus {b}, so its sign may be reversed."
        elif step.op == "divide" and step.args[0].kind == "step":
            change = program.steps[int(step.args[0].raw[1:])]
            base = year(step.args[1])
            compared = [year(each) for each in change.args] if change.op == "subtract" else []
            known = [each for each in compared if each]
            if base and len(known) == 2 and known[0] != known[1] and base == max(known):
                return f"The change is divided by the value of {base}, the later year."
    return ""


def _share_problem(question: str, result: Calculation) -> str:
    if isinstance(result.value, bool) or not SHARE.search(question) or CHANGE.search(question):
        return ""
    if 0 <= result.value <= 1:
        return ""
    return f"The question asks for a part of a whole, but the result is {result.display}."


def _kind_problem(question: str, result: Calculation) -> str:
    asks_percent = re.search(r"\b(?:what|which|by what|the) (?:percent|percentage)\b", question)
    points = re.search(r"\bpoints?\b|\bas a percent|differ", question)
    if not asks_percent or points or result.result_kind == "ratio":
        return ""
    return "The question asks for a percentage, and the result is not one."
