"""Runs FinQA programs by the rules of the official script, including its odd ones.

It uses binary floats, ignores units, takes the last of several rows with the same name and
rounds to five places. The product must do none of that, so this file sits behind the
import ban (decision 3). The rules come from code/evaluate/evaluate.py in czyssrs/FinQA.
"""

import re
from collections.abc import Iterable, Sequence
from typing import NamedTuple

OPERATIONS = (
    *("add", "subtract", "multiply", "divide", "exp", "greater"),
    *("table_max", "table_min", "table_sum", "table_average"),
)
STEP = re.compile(r"(\w+)\(([^()]*)\)")


class InvalidProgram(Exception):
    """The official script would count this program as wrong."""


class BenchmarkStep(NamedTuple):
    op: str
    first: str
    second: str  # "none" for table operations


def parse(text: str) -> tuple[BenchmarkStep, ...]:
    """Read "subtract(650, 500), divide(#0, 500)"."""
    steps = []
    for op, arguments in STEP.findall(text):
        parts = arguments.split(", ")
        if op not in OPERATIONS or len(parts) != 2:
            raise InvalidProgram(f"{op} with {len(parts)} arguments")
        steps.append(BenchmarkStep(op, *parts))
    if not steps or format_program(steps) != text:
        raise InvalidProgram("the text holds something other than steps")
    return tuple(steps)


def format_program(steps: Iterable[BenchmarkStep]) -> str:
    return ", ".join(f"{step.op}({step.first}, {step.second})" for step in steps)


def execute(
    steps: Iterable[BenchmarkStep], table: Sequence[Sequence[str]], *, places: int = 5
) -> float | str:
    """The result as FinQA stores it: rounded to five places, or "yes" or "no"."""
    results: list[float | str] = []
    try:
        for step in steps:
            results.append(_run(step, results, table))
        last = results[-1]
        return last if isinstance(last, str) else round(last, places)
    except (ArithmeticError, LookupError, TypeError, ValueError) as error:
        raise InvalidProgram(str(error)) from error


def _run(
    step: BenchmarkStep, results: list[float | str], table: Sequence[Sequence[str]]
) -> float | str:
    if step.op.startswith("table_"):
        rows = {row[0]: row[1:] for row in table}  # a repeated name keeps its last row
        values = [_number(cell.replace("$", "").split("(")[0].strip()) for cell in rows[step.first]]
        if step.op == "table_max":
            return max(values)
        if step.op == "table_min":
            return min(values)
        return sum(values) / (len(values) if step.op == "table_average" else 1)

    a, b = (_argument(text, results) for text in (step.first, step.second))
    match step.op:
        case "add":
            return a + b
        case "subtract":
            return a - b
        case "multiply":
            return a * b
        case "divide":
            return a / b
        case "exp":
            power = a**b
            if isinstance(power, complex):
                raise InvalidProgram("a root of a negative number")
            return float(power)
        case _:
            return "yes" if a > b else "no"


def _argument(text: str, results: list[float | str]) -> float:
    if not text.startswith("#"):
        return _number(text)
    index = int(text[1:])
    if not 0 <= index < len(results):
        raise InvalidProgram(f"{text} is not an earlier step")
    result = results[index]
    if isinstance(result, str):
        raise InvalidProgram(f"{text} is yes or no")
    return result


def _number(text: str) -> float:
    text = text.replace(",", "")
    if text.startswith("const_"):
        text = text.removeprefix("const_")
        return float("-1" if text == "m1" else text)
    if "%" in text:
        return float(text.replace("%", "")) / 100
    return float(text)
