"""Writes the program behind an answer in the form that FinQA's official script reads.

The script knows no units. So numbers are written as printed, without currency and scale, and it
calculates with them as it does with FinQA's own programs.
"""

import re
from collections.abc import Iterable

from app.calculation.engine import HARMLESS
from app.calculation.program import TABLE_OPERATIONS, Operand
from app.normalization.numbers import Number, read_cell
from app.normalization.pages import EvidenceUnit
from app.workflow.answer import Answer

NO_PROGRAM = ["none", "EOF"]  # the script counts it as wrong
DIGITS = re.compile(r"\d[\d,]*(?:\.\d+)?|\.\d+")


def tokens(answer: Answer | None, evidence: Iterable[EvidenceUnit]) -> list[str]:
    """Such as "subtract(", "650", "500", ")", "EOF"."""
    if answer is None or answer.program is None or answer.calculation is None:
        return NO_PROGRAM
    if not answer.program.steps:
        # FinQA has no program without a step. This one gives the looked-up number.
        found = number(answer.calculation.citations[0].raw)
        return ["multiply(", found, "const_1", ")", "EOF"]
    rows = {unit.id: unit.cells[0].raw for unit in evidence if unit.cells}
    written: list[str] = []
    for step in answer.program.steps:
        if step.op in TABLE_OPERATIONS:
            arguments = [rows[step.args[0].source_id or ""], "none"]
        else:
            arguments = [_operand(each) for each in step.args]
        written += [f"{step.op}(", *arguments, ")"]
    return [*written, "EOF"]


def _operand(operand: Operand) -> str:
    if operand.kind == "step":
        return operand.raw
    if operand.kind == "constant":
        return f"const_{operand.raw.replace('-', 'm')}"
    return number(HARMLESS.sub("", operand.raw))


def number(raw: str) -> str:
    found, digits = read_cell(raw), DIGITS.search(raw)
    if not isinstance(found, Number) or digits is None:
        raise ValueError(f"{raw} is not one number")
    sign = "-" if found.value < 0 else ""
    return f"{sign}{digits[0].replace(',', '')}{'%' if found.is_percent else ''}"
