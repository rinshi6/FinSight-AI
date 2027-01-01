"""Damages FinQA's correct programs on purpose and counts how many errors are noticed.

Programs that get a warning before they are damaged are counted as false alarms and not used.
"""

import random
import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from app.calculation.engine import Calculation, calculate
from app.calculation.program import CalculationError, Operand, Program, Step
from app.evaluation.engine_report import runnable
from app.evaluation.labels import Label
from app.normalization.pages import EvidenceUnit, Page, TableCell
from app.verification.checks import HARD, verify, years_of

QUESTION_CHECKS = ("years", "direction", "share", "result_kind")
ASKS_RATIO = re.compile(r"percent|portion|ratio|proportion")


class Kind(StrEnum):
    YEAR = "wrong year"  # the same row, another year
    SIGN = "wrong sign"  # the first subtraction the wrong way round
    SCALE = "wrong scale"  # a ratio times 100, or a number times 1,000
    UNIT = "wrong unit"  # a percentage instead of an amount, or the reverse
    CITATION = "wrong citation"  # the right number, but the ID of another cell
    ROW = "wrong row"  # the same year, another row


@dataclass(frozen=True)
class Seeded:
    kind: Kind
    noticed_by: Literal["engine", "question"] | None


def results(
    labels: Iterable[Label], questions: Mapping[str, str], pages: Mapping[str, Page]
) -> tuple[list[Seeded], list[tuple[str, ...]]]:
    """The noticed errors, and for each correct program the names of its false alarms."""
    seeded: list[Seeded] = []
    alarms: list[tuple[str, ...]] = []
    for label in labels:
        page, question = pages[label.key], questions[label.key]
        program = runnable(label, page)
        if program is None:
            continue
        program = _with_kind(program, question, page.evidence)
        failed = _failed(question, program, calculate(program, page.evidence), page.evidence)
        alarms.append(failed)
        if not failed:
            seeded += seed(label.key, question, program, page.evidence)
    return seeded, alarms


def seed(
    key: str, question: str, program: Program, evidence: Iterable[EvidenceUnit]
) -> Iterator[Seeded]:
    """One error of each kind, if the program allows it and the result really changes."""
    units = tuple(evidence)
    right = calculate(program, units)
    for kind in Kind:
        damaged = damage(kind, program, units, key)
        if damaged is None:
            continue
        try:
            result = calculate(damaged, units)
        except CalculationError:
            yield Seeded(kind, "engine")
            continue
        if (result.value, result.unit_multiplier) != (right.value, right.unit_multiplier):
            failed = _failed(question, damaged, result, units)
            yield Seeded(kind, "question" if failed else None)


def damage(
    kind: Kind, program: Program, evidence: Iterable[EvidenceUnit], key: str
) -> Program | None:
    if kind is Kind.SIGN:
        first = next((i for i, s in enumerate(program.steps) if s.op == "subtract"), None)
        if first is None:
            return None
        steps = list(program.steps)
        steps[first] = Step(op="subtract", args=steps[first].args[::-1])
        return program.model_copy(update={"steps": steps})
    if kind is Kind.SCALE:
        if program.result_kind == "boolean":
            return None
        factor = "100" if program.result_kind == "ratio" else "1000"
        last = Operand(kind="step", raw=f"#{len(program.steps) - 1}")
        step = Step(op="multiply", args=[last, Operand(kind="constant", raw=factor)])
        return program.model_copy(update={"steps": [*program.steps, step]})

    choices = list(_other_cells(kind, program, evidence))
    if not choices:
        return None
    # The same choice on every computer, because the seed is the question's key.
    wrong, other = random.Random(f"{key} {kind}").choice(choices)  # noqa: S311
    raw = wrong.raw if kind is Kind.CITATION else other.value.raw if other.value else ""
    new = Operand(kind="source", source_id=other.id, raw=raw)

    def replaced(operand: Operand) -> Operand:
        return new if operand == wrong else operand

    steps = [Step(op=s.op, args=[replaced(a) for a in s.args]) for s in program.steps]
    return program.model_copy(update={"steps": steps})


def _other_cells(
    kind: Kind, program: Program, evidence: Iterable[EvidenceUnit]
) -> Iterator[tuple[Operand, TableCell]]:
    """Each operand with the cells that this kind of error would take instead."""
    # The first row is the header, and its years are not values.
    rows = [unit for unit in evidence if not unit.id.endswith("#table_0")]
    cells = {c.id: c for unit in rows for c in unit.cells[1:] if c.value}
    operands = {a for s in program.steps for a in s.args if a.source_id in cells}
    for operand in sorted(operands, key=str):
        cell = cells[operand.source_id or ""]
        for other in cells.values():
            if _fits(kind, cell, other):
                yield operand, other


def _fits(kind: Kind, cell: TableCell, other: TableCell) -> bool:
    assert cell.value and other.value  # noqa: S101 - only cells with a value come here
    row, _, column = cell.id.rpartition("_")
    other_row, _, other_column = other.id.rpartition("_")
    if other.value.value == cell.value.value:
        return False
    same_unit = other.value.is_percent == cell.value.is_percent
    rules: dict[Kind, Callable[[], bool]] = {
        Kind.YEAR: lambda: (
            row == other_row
            and same_unit
            and bool(years_of(cell) and years_of(other))
            and years_of(cell) != years_of(other)
        ),
        Kind.UNIT: lambda: column == other_column and not same_unit,
        Kind.CITATION: lambda: row == other_row or column == other_column,
        Kind.ROW: lambda: column == other_column and same_unit,
    }
    return rules[kind]()


def _with_kind(program: Program, question: str, evidence: Iterable[EvidenceUnit]) -> Program:
    """FinQA does not say if a result is a ratio, so take it from the question if it fits."""
    if program.result_kind == "boolean" or not ASKS_RATIO.search(question):
        return program
    ratio = program.model_copy(update={"result_kind": "ratio"})
    try:
        calculate(ratio, evidence)
    except CalculationError:
        return program
    return ratio


def _failed(
    question: str, program: Program, result: Calculation, evidence: Iterable[EvidenceUnit]
) -> tuple[str, ...]:
    return tuple(c.name for c in verify(question, program, result, evidence) if not c.passed)


def to_markdown(
    seeded: Mapping[str, list[Seeded]], alarms: Mapping[str, list[tuple[str, ...]]]
) -> str:
    """The report stored in docs/verification-report.md."""
    lines = [
        "# How well the checks work",
        "",
        "Generated by `uv run python scripts/dataset.py`. Do not edit it by hand.",
        "",
        "Every correct FinQA program that our engine can run is damaged in up to six ways, one at",
        "a time. The engine refuses some of the damaged programs, and the question checks warn",
        "about others. The rules were written with examples from both splits in view, so they may",
        "notice a little less on new questions.",
        "",
        "These errors are invented. The report does not say how often a model makes them.",
        "",
        "## Errors that were noticed",
        "",
        "| Split | Error | Programs | Refused by the engine | Warning | Missed | Noticed |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for split, found in seeded.items():
        for kind in Kind:
            by = Counter(each.noticed_by for each in found if each.kind is kind)
            if total := by.total():
                row = (split, kind, total, by["engine"], by["question"], by[None])
                lines.append(f"| {' | '.join(map(str, row))} | {1 - by[None] / total:.1%} |")
    lines += [
        "",
        "## False alarms",
        "",
        "Correct programs that get a warning. Some of them are mistakes in FinQA.",
        "",
        "| Split | Correct programs | With a warning | Years | Direction | Share | Result kind |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for split, each_failed in alarms.items():
        names = Counter(name for failed in each_failed for name in failed)
        flagged = sum(bool(failed) for failed in each_failed)
        share = f"{flagged} ({flagged / len(each_failed):.1%})"
        counts = [names[name] for name in QUESTION_CHECKS]
        lines.append(f"| {' | '.join(map(str, (split, len(each_failed), share, *counts)))} |")
    hard = sum(name in HARD for each in alarms.values() for failed in each for name in failed)
    lines += [
        "",
        f"The two hard checks, sources and second calculation, failed {hard} times on them.",
    ]
    return "\n".join(lines) + "\n"
