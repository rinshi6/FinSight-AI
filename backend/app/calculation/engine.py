"""Checks a program, fetches its operands from the evidence, and runs it with exact decimals."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal, DecimalException, DivisionByZero, InvalidOperation

from app.calculation import display, quantity
from app.calculation.program import (
    CONSTANTS,
    MAX_STEPS,
    OPERATIONS,
    TABLE_OPERATIONS,
    CalculationError,
    ErrorCode,
    Operand,
    Program,
    ResultKind,
)
from app.calculation.quantity import ONE, Quantity
from app.normalization.numbers import Number, read_cell
from app.normalization.pages import EvidenceUnit, TableCell

SIGNS = {"add": "+", "subtract": "-", "multiply": "*", "divide": "/", "exp": "**", "greater": ">"}
ARITHMETIC = {
    "add": quantity.add,
    "subtract": quantity.subtract,
    "multiply": quantity.multiply,
    "divide": quantity.divide,
    "exp": quantity.power,
}
LONGEST_FORMULA = 200
# Words that models repeat with a number and that do not change it. "cents" would.
HARMLESS = re.compile(
    r"\b(?:approximately|about|nearly|loss of|shares?|years?|per share|annually|square feet)\b"
)


@dataclass(frozen=True)
class Citation:
    source_id: str
    label: str  # "revenue, 2023", or the whole sentence
    raw: str  # as printed
    value: Decimal
    currency: str | None
    unit_multiplier: Decimal | None


@dataclass(frozen=True)
class StepResult:
    op: str
    value: Decimal | bool
    currency: str | None = None
    unit_multiplier: Decimal | None = None


@dataclass(frozen=True)
class Calculation:
    value: Decimal | bool
    result_kind: ResultKind
    currency: str | None
    unit_multiplier: Decimal | None  # None when the page does not state it
    formula: str
    steps: tuple[StepResult, ...]
    citations: tuple[Citation, ...]
    limitations: tuple[str, ...]
    display: str


@dataclass
class _Run:
    """What the steps collect on the way."""

    units: Mapping[str, EvidenceUnit]
    cells: Mapping[str, TableCell]
    results: list[Quantity | bool] = field(default_factory=list)
    formulas: list[str] = field(default_factory=list)
    citations: dict[tuple[str, str], Citation] = field(default_factory=dict)
    assumed_equal_scales: bool = False


def calculate(
    program: Program, evidence: Iterable[EvidenceUnit], *, style: display.Style | None = None
) -> Calculation:
    """Run a program. Every problem raises CalculationError with its code and step."""
    units = {unit.id: unit for unit in evidence}
    run = _Run(units, {cell.id: cell for unit in units.values() for cell in unit.cells})
    _check_structure(program, run)

    for number, step in enumerate(program.steps, start=1):
        try:
            _run_step(step.op, step.args, run)
        except CalculationError as error:
            raise CalculationError(error.code, error.message, number) from error
        except DivisionByZero as error:
            raise CalculationError(
                ErrorCode.DIVISION_BY_ZERO, "Division by zero", number
            ) from error
        except DecimalException as error:
            reason = (
                "This has no real result"
                if isinstance(error, InvalidOperation)
                else "The result is too large or too small"
            )
            raise CalculationError(ErrorCode.NOT_A_NUMBER, reason, number) from error
    return _finish(program, run, style)


def look_up(operand: Operand | None, evidence: Iterable[EvidenceUnit]) -> Calculation:
    """One cited number as a result, for questions that need no calculation."""
    if operand is None or operand.kind != "source":
        raise CalculationError(ErrorCode.INVALID_ARGUMENTS, "The answer needs one cited number")
    units = {unit.id: unit for unit in evidence}
    run = _Run(units, {cell.id: cell for unit in units.values() for cell in unit.cells})
    program = Program(steps=[], result_kind="number")
    if problem := _check_operand(operand, "add", 1, program, run):
        raise CalculationError(*problem)
    found = _fetch(operand, run)
    run.results.append(found)
    run.formulas.append(_as_printed(found))
    kind: ResultKind = "ratio" if found.is_percent else "number"
    return _finish(program.model_copy(update={"result_kind": kind}), run, None)


def _check_structure(program: Program, run: _Run) -> None:
    """Everything that can be said before calculating. Nothing runs if any step is wrong."""
    if not program.steps:
        raise CalculationError(ErrorCode.INVALID_ARGUMENTS, "The program has no steps", 1)
    for number, step in enumerate(program.steps, start=1):

        def refuse(code: ErrorCode, message: str, at: int = number) -> CalculationError:
            return CalculationError(code, message, at)

        if number > MAX_STEPS:
            raise refuse(ErrorCode.INVALID_ARGUMENTS, f"More than {MAX_STEPS} steps")
        if step.op not in OPERATIONS:
            raise refuse(
                ErrorCode.UNKNOWN_OPERATION, f"Use one of these operations: {', '.join(OPERATIONS)}"
            )
        expected = 1 if step.op in TABLE_OPERATIONS else 2
        if len(step.args) != expected:
            raise refuse(
                ErrorCode.INVALID_ARGUMENTS,
                f"{step.op} takes {expected} operand(s), not {len(step.args)}",
            )
        for operand in step.args:
            problem = _check_operand(operand, step.op, number, program, run)
            if problem:
                raise refuse(*problem)
    last = program.steps[-1]
    if (program.result_kind == "boolean") != (last.op == "greater"):
        raise CalculationError(
            ErrorCode.WRONG_RESULT_KIND,
            "A boolean result ends with greater, and greater gives nothing else",
            len(program.steps),
        )
    if program.result_kind == "ratio" and last.op == "multiply" and _multiplies_by_100(last.args):
        raise CalculationError(
            ErrorCode.SCALE_ERROR,
            "A ratio is stored as a fraction, so 0.3 already means 30%. Leave out the last step",
            len(program.steps),
        )


def _check_operand(
    operand: Operand, op: str, number: int, program: Program, run: _Run
) -> tuple[ErrorCode, str] | None:
    if op in TABLE_OPERATIONS:
        if operand.kind != "source":
            return ErrorCode.INVALID_ARGUMENTS, f"{op} takes the ID of one table row"
        unit = run.units.get(operand.source_id or "")
        if unit is None and operand.source_id not in run.cells:
            return ErrorCode.MISSING_OPERAND, "This table row is not in the evidence"
        if unit is None or unit.kind != "table_row":
            return ErrorCode.INVALID_ARGUMENTS, f"{op} takes the ID of one table row"
        return None

    match operand.kind:
        case "step":
            if not re.fullmatch(r"#\d{1,2}", operand.raw, re.ASCII):
                return ErrorCode.BAD_REFERENCE, "An earlier step is written as #0, #1 and so on"
            index = int(operand.raw[1:])
            if index >= number - 1:
                return ErrorCode.BAD_REFERENCE, f"{operand.raw} is not an earlier step"
            if program.steps[index].op == "greater":
                return ErrorCode.BAD_REFERENCE, f"{operand.raw} is a yes or no, not a number"
        case "constant":
            if _constant(operand.raw) is None:
                allowed = ", ".join(display.exact(c) for c in sorted(CONSTANTS))
                return ErrorCode.CONSTANT_NOT_APPROVED, f"The approved constants are {allowed}"
        case "source":
            unit = run.units.get(operand.source_id or "")
            if unit is None and operand.source_id not in run.cells:
                return ErrorCode.MISSING_OPERAND, "This source is not in the evidence"
            if unit is not None and unit.kind == "table_row":
                return ErrorCode.INVALID_ARGUMENTS, "Cite one cell of this row, not the whole row"
    return None


def _constant(raw: str) -> Decimal | None:
    if not re.fullmatch(r"-?\d{1,12}", raw, re.ASCII):
        return None
    value = Decimal(raw)
    return value if value in CONSTANTS else None


def _multiplies_by_100(args: list[Operand]) -> bool:
    return any(a.kind == "constant" and _constant(a.raw) == quantity.HUNDRED for a in args)


def _run_step(op: str, args: list[Operand], run: _Run) -> None:
    if op in TABLE_OPERATIONS:
        result, formula = _run_on_row(op, run.units[args[0].source_id or ""], run)
        run.results.append(result)
        run.formulas.append(formula)
        return

    a, b = (_fetch(operand, run) for operand in args)
    if op == "greater":
        run.results.append(quantity.is_greater(a, b))
    else:
        if op == "divide" and _in_one_column(args, run):
            a, b = _with_scale_of(a, b), _with_scale_of(b, a)
        if op == "divide" and a.scale is None and b.scale is None:
            run.assumed_equal_scales = True
        result = ARITHMETIC[op](a, b)
        if not result.value.is_finite():  # zero to a negative power gives infinity
            raise CalculationError(ErrorCode.NOT_A_NUMBER, "The result is not finite")
        run.results.append(result)
    left, right = (_in_formula(o, q, run) for o, q in zip(args, (a, b), strict=True))
    run.formulas.append(f"{left} {SIGNS[op]} {right}")


def _in_one_column(args: list[Operand], run: _Run) -> bool:
    """Whether both are cells of one column, and the page states the scale of only one.

    Tables often print "$" and its scale only in the first and the last row.
    """
    cells = [run.cells.get(operand.source_id or "") for operand in args]
    numbers = [cell.value for cell in cells if cell and cell.value]
    columns = {(c.id.partition("#")[0], c.id.rpartition("_")[2]) for c in cells if c}
    scales = [number.unit_multiplier for number in numbers if not number.is_percent]
    if len(scales) != 2 or len(columns) != 1 or scales.count(None) != 1:
        return False
    run.assumed_equal_scales = True
    return True


def _with_scale_of(value: Quantity, other: Quantity) -> Quantity:
    return value if value.scale is not None else replace(value, scale=other.scale)


def _run_on_row(op: str, unit: EvidenceUnit, run: _Run) -> tuple[Quantity, str]:
    cells = unit.cells[1:]  # the first one is the label
    if not cells:
        raise CalculationError(ErrorCode.MISSING_OPERAND, "This row has no values")
    values = [_cite(cell.id, _cell_number(cell), _label(cell), run) for cell in cells]
    result = values[0]
    for value in values[1:]:
        if op == "table_max":
            result = value if quantity.is_greater(value, result) else result
        elif op == "table_min":
            result = value if quantity.is_greater(result, value) else result
        else:
            result = quantity.add(result, value)
    if op == "table_average":
        result = quantity.average(result, len(values))
    name = op.removeprefix("table_")
    return result, f"{name}({', '.join(_as_printed(value) for value in values)})"


def _fetch(operand: Operand, run: _Run) -> Quantity:
    if operand.kind == "step":
        result = run.results[int(operand.raw[1:])]
        assert isinstance(result, Quantity)  # noqa: S101 - checked before the first step
        return result
    if operand.kind == "constant":
        return Quantity(Decimal(operand.raw), is_constant=True)

    source_id = operand.source_id or ""
    cell = run.cells.get(source_id)
    if cell is not None:
        numbers, label = [_cell_number(cell)], _label(cell)
    else:
        unit = run.units[source_id]
        numbers, label = list(unit.numbers), unit.text
    return _cite(source_id, _find(operand.raw, numbers), label, run)


def _cell_number(cell: TableCell) -> Number:
    if cell.value is None:
        raise CalculationError(
            ErrorCode.MISSING_OPERAND, f"{_label(cell)} has no value ({cell.no_value_reason})"
        )
    return cell.value


def _find(raw: str, numbers: list[Number]) -> Number:
    """The source's number that the operand repeats. Its sign and percent mark must agree."""
    wanted = read_cell(HARMLESS.sub("", raw))
    if not isinstance(wanted, Number):
        raise CalculationError(ErrorCode.OPERAND_MISMATCH, "The operand is not one number")
    found = {
        (n.value, n.is_percent, n.currency, n.unit_multiplier): n
        for n in numbers
        if (n.value, n.is_percent) == (wanted.value, wanted.is_percent)
        and wanted.currency in (None, n.currency)
        and wanted.unit_multiplier in (None, n.unit_multiplier)
    }
    if len(found) == 1:
        return next(iter(found.values()))
    if found:
        raise CalculationError(
            ErrorCode.OPERAND_MISMATCH,
            "The source has this number with different units. Repeat it with its unit",
        )
    printed = ", ".join(display.exact(n.value) for n in numbers[:10]) or "no number"
    raise CalculationError(
        ErrorCode.OPERAND_MISMATCH, f"The source does not have this number. It has: {printed}"
    )


def _cite(source_id: str, number: Number, label: str, run: _Run) -> Quantity:
    scale = ONE if number.is_percent else number.unit_multiplier
    citation = Citation(source_id, label, number.raw, number.value, number.currency, scale)
    run.citations.setdefault((source_id, number.raw), citation)
    return Quantity(number.value, number.currency, scale, is_percent=number.is_percent)


def _label(cell: TableCell) -> str:
    return ", ".join(part for part in (cell.row_label, cell.column_label) if part) or cell.id


def _in_formula(operand: Operand, value: Quantity, run: _Run) -> str:
    if operand.kind != "step":
        return _as_printed(value)
    formula = run.formulas[int(operand.raw[1:])]
    if len(formula) > LONGEST_FORMULA:  # steps that reuse each other double it every time
        return operand.raw
    return formula if formula.endswith(")") and formula[0].isalpha() else f"({formula})"


def _as_printed(value: Quantity) -> str:
    text = display.exact_percent(value.value) if value.is_percent else display.exact(value.value)
    return f"({text})" if value.value < 0 else text


def _finish(program: Program, run: _Run, style: display.Style | None) -> Calculation:
    last = run.results[-1]
    kind = program.result_kind
    if isinstance(last, bool):
        last = Quantity(Decimal(last))
    elif kind == "ratio":
        if last.scale not in (ONE, None) or (last.currency and not last.may_be_ratio):
            raise CalculationError(
                ErrorCode.WRONG_RESULT_KIND,
                "The result still has a unit, so it is a number and not a ratio",
                len(program.steps),
            )
        last = Quantity(last.value, scale=last.scale)
    value: Decimal | bool = run.results[-1] is True if kind == "boolean" else last.value

    limitations = []
    unknown = [c for c in run.citations.values() if c.unit_multiplier is None]
    if unknown:
        listed = ", ".join(dict.fromkeys(c.raw for c in unknown))
        limitations.append(f"The page does not state the scale of: {listed}.")
    if run.assumed_equal_scales:
        limitations.append("Both sides of a division were assumed to have the same scale.")
    return Calculation(
        value=value,
        result_kind=kind,
        currency=last.currency,
        unit_multiplier=last.scale,
        formula=run.formulas[-1],
        # A looked-up number is a result without a step.
        steps=tuple(
            _step_result(s.op, r) for s, r in zip(program.steps, run.results, strict=False)
        ),
        citations=tuple(run.citations.values()),
        limitations=tuple(limitations),
        display=display.as_text(
            value,
            style or ("percent" if kind == "ratio" else "number"),
            last.currency,
            last.scale,
        ),
    )


def _step_result(op: str, result: Quantity | bool) -> StepResult:
    if isinstance(result, bool):
        return StepResult(op, result)
    return StepResult(op, result.value, result.currency, result.scale)
