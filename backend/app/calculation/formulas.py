"""Financial formulas by name. Each one becomes an ordinary program, so every check applies."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Literal

from app.calculation.display import Style
from app.calculation.engine import Calculation, calculate
from app.calculation.program import CalculationError, ErrorCode, Operand, Program, Step
from app.normalization.pages import EvidenceUnit, TableCell

YEAR = re.compile(r"\b(?:19|20)\d\d\b")


@dataclass(frozen=True)
class Formula:
    inputs: tuple[str, ...]
    steps: tuple[tuple[str, tuple[str, str]], ...]  # an input's name, "#0", or a constant
    periods: Literal["same", "start before end"] = "same"
    style: Style = "percent"


def _quotient(top: str, bottom: str, style: Style = "percent") -> Formula:
    return Formula((top, bottom), (("divide", (top, bottom)),), style=style)


FORMULAS = {
    "growth": Formula(
        ("start", "end"),
        (("subtract", ("end", "start")), ("divide", ("#0", "start"))),
        periods="start before end",
    ),
    "cagr": Formula(
        ("start", "end", "years"),
        (
            ("divide", ("end", "start")),
            ("divide", ("1", "years")),
            ("exp", ("#0", "#1")),
            ("subtract", ("#2", "1")),
        ),
        periods="start before end",
    ),
    "gross_margin": _quotient("gross_profit", "revenue"),
    "operating_margin": _quotient("operating_income", "revenue"),
    "net_margin": _quotient("net_income", "revenue"),
    "current_ratio": _quotient("current_assets", "current_liabilities", "times"),
    "debt_to_equity": _quotient("total_debt", "total_equity", "times"),
    "return_on_assets": _quotient("net_income", "total_assets"),
    "return_on_equity": _quotient("net_income", "total_equity"),
}


def calculate_formula(
    name: str, inputs: Mapping[str, Operand], evidence: Iterable[EvidenceUnit]
) -> Calculation:
    formula = FORMULAS.get(name)
    if formula is None:
        raise CalculationError(
            ErrorCode.UNKNOWN_OPERATION, f"Use one of these formulas: {', '.join(FORMULAS)}"
        )
    if set(inputs) != set(formula.inputs):
        raise CalculationError(
            ErrorCode.INVALID_ARGUMENTS, f"{name} needs exactly: {', '.join(formula.inputs)}"
        )
    if any(operand.kind == "step" for operand in inputs.values()):
        raise CalculationError(
            ErrorCode.INVALID_ARGUMENTS, "The inputs of a formula are sources or constants"
        )

    units = list(evidence)
    limitations = _check_periods(formula, inputs, units)
    steps = [
        Step(op=op, args=[_operand(part, inputs) for part in parts]) for op, parts in formula.steps
    ]
    result = calculate(Program(steps=steps, result_kind="ratio"), units, style=formula.style)

    if formula.periods == "start before end":
        cited = {citation.source_id: citation.value for citation in result.citations}
        start, end = (
            cited.get(inputs[part].source_id or "", Decimal(1)) for part in formula.inputs[:2]
        )
        if name == "cagr" and (start <= 0 or end <= 0):
            raise CalculationError(
                ErrorCode.NOT_A_NUMBER, "A yearly growth rate needs two positive values"
            )
        if start < 0:
            limitations.append(
                "The starting value is negative, so the sign of this growth rate is misleading."
            )
    return replace(result, limitations=(*result.limitations, *limitations))


def _operand(part: str, inputs: Mapping[str, Operand]) -> Operand:
    if part.startswith("#"):
        return Operand(kind="step", raw=part)
    return inputs[part] if part in inputs else Operand(kind="constant", raw=part)


def _check_periods(
    formula: Formula, inputs: Mapping[str, Operand], evidence: Iterable[EvidenceUnit]
) -> list[str]:
    """Refuse periods that do not fit together, and report the ones that cannot be told."""
    cells = {cell.id: cell for unit in evidence for cell in unit.cells}
    first, second = (
        _period(cells.get(inputs[part].source_id or "")) for part in formula.inputs[:2]
    )
    if first is None or second is None:
        return ["The period of at least one value is not clear, so check that the periods fit."]
    if formula.periods == "same":
        if first != second:
            raise CalculationError(
                ErrorCode.PERIOD_MISMATCH,
                f"The values are from {first} and {second}, but this needs one period",
            )
        return []
    if first >= second:
        raise CalculationError(
            ErrorCode.PERIOD_MISMATCH, f"The start is {first}, which is not before {second}"
        )
    years = inputs.get("years")
    if years and years.raw != str(second - first):
        raise CalculationError(
            ErrorCode.PERIOD_MISMATCH,
            f"From {first} to {second} is {second - first} years, not {years.raw}",
        )
    return []


def _period(cell: TableCell | None) -> int | None:
    if cell is None:
        return None
    for label in (cell.column_label, cell.row_label):
        if years := set(YEAR.findall(label)):
            return int(years.pop()) if len(years) == 1 else None
    return None
