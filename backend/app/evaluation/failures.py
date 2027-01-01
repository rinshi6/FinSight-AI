"""Gives every failed question one main cause, and picks the ones that are read by hand.

Code can only see some causes. So a review can overrule it, also with two causes that code never
gives: a wrong unit, and a question or label that is itself wrong.
"""

import hashlib
from collections.abc import Iterable, Mapping
from decimal import Decimal
from enum import StrEnum
from typing import Any

from app.evaluation.benchmark import BenchmarkStep, parse
from app.evaluation.labels import Label
from app.evaluation.metrics import Category


class Cause(StrEnum):
    API = "API failure"
    RETRIEVAL = "missed retrieval"  # the question's page was not among those read
    ABSTENTION = "wrong abstention"  # it was, and the model saw too little on it
    INVALID = "invalid program"  # refused by our engine, or no usable reply
    SCALE = "scale"
    SIGN = "sign"
    EVIDENCE = "wrong evidence"  # other numbers than FinQA's program
    OPERATION = "wrong operation"
    ORDER = "wrong operand order"
    OTHER = "other"
    UNIT = "unit"  # only from a review
    ANNOTATION = "annotation problem"  # only from a review


def cause(row: Mapping[str, Any], label: Label, document_id: str) -> Cause:
    """The first cause that applies, for a question that was not answered correctly."""
    if row["outcome"] in ("error", "not made"):
        return Cause.API
    if document_id not in row["pages"]:
        return Cause.RETRIEVAL
    if row["category"] == Category.NO_ANSWER:
        missing = row.get("reason") == "evidence_missing"
        return Cause.ABSTENTION if missing else Cause.INVALID
    if row["category"] == Category.SCALE:
        return Cause.SCALE
    if row["category"] == Category.SIGN:
        return Cause.SIGN
    ours, gold = _steps(row["program"]), parse(label.program)
    if not _same_numbers(ours, gold) and not _same_rows(row, ours, gold, label, document_id):
        return Cause.EVIDENCE
    if [step.op for step in ours] != [step.op for step in gold]:
        return Cause.OPERATION
    if any(a[1:] != b[1:] and a[1:] == b[:0:-1] for a, b in zip(ours, gold, strict=True)):
        return Cause.ORDER
    return Cause.OTHER


def _steps(tokens: list[str]) -> tuple[BenchmarkStep, ...]:
    return tuple(
        BenchmarkStep(tokens[i].rstrip("("), tokens[i + 1], tokens[i + 2])
        for i in range(0, len(tokens) - 1, 4)
    )


def _same_numbers(ours: Iterable[BenchmarkStep], gold: Iterable[BenchmarkStep]) -> bool:
    return _numbers(ours) == _numbers(gold)


def _numbers(steps: Iterable[BenchmarkStep]) -> set[Decimal]:
    """Without sign and percent mark, because those are other causes."""
    texts = [
        text
        for step in steps
        if not step.op.startswith("table_")
        for text in step[1:]
        if not text.startswith(("#", "const_"))
    ]
    return {Decimal(text.strip("-%")) for text in texts}


def _same_rows(
    row: Mapping[str, Any],
    ours: Iterable[BenchmarkStep],
    gold: Iterable[BenchmarkStep],
    label: Label,
    document_id: str,
) -> bool:
    """A program on a whole row names the row and no numbers, so the rows are compared."""
    if not any(step.op.startswith("table_") for step in (*ours, *gold)):
        return False
    cited = {source.partition("_c")[0] for source in row["sources"]}
    return {f"{document_id}#{unit}" for unit in label.gold_inds} <= cited


def to_read(causes: Mapping[str, Cause], retrieval: int = 15, others: int = 45) -> list[str]:
    """The failures that are read by hand. A hash picks them, so that nobody chooses."""
    ordered = sorted(causes, key=lambda key: hashlib.sha256(key.encode()).hexdigest())
    missed = [key for key in ordered if causes[key] is Cause.RETRIEVAL]
    rest = [key for key in ordered if causes[key] is not Cause.RETRIEVAL]
    return missed[:retrieval] + rest[:others]
