"""Our programs in the form that FinQA's official script reads."""

from typing import Any

import pytest
from app.calculation.engine import calculate, look_up
from app.calculation.program import Operand, Program, Step
from app.evaluation.finqa_format import NO_PROGRAM, number, tokens
from app.workflow.answer import Answer
from plans import DOC, EVIDENCE


def source(short: str, raw: str) -> Operand:
    return Operand(kind="source", source_id=f"{DOC}#{short}", raw=raw)


def written(*steps: tuple[str, list[Operand]], kind: Any = "number") -> list[str]:
    program = Program(steps=[Step(op=op, args=args) for op, args in steps], result_kind=kind)
    result = calculate(program, EVIDENCE)
    answer = Answer("answered", "", result, None, (), (), program=program)
    return tokens(answer, EVIDENCE)


def test_numbers_are_written_as_printed_without_their_unit() -> None:
    first = Operand(kind="step", raw="#0")
    constant = Operand(kind="constant", raw="-1")
    revenue, before = source("table_1_c1", "$ 650"), source("table_1_c2", "500")
    steps = [("subtract", [revenue, before]), ("divide", [first, before])]

    assert " ".join(written(*steps, kind="ratio")) == ("subtract( 650 500 ) divide( #0 500 ) EOF")
    assert " ".join(written(("multiply", [source("table_2_c1", "12%"), constant]))) == (
        "multiply( 12% const_m1 ) EOF"
    )


def test_a_row_is_written_by_its_name() -> None:
    row = Operand(kind="source", source_id=f"{DOC}#table_1", raw="")
    assert " ".join(written(("table_sum", [row]))) == "table_sum( revenue none ) EOF"


def test_a_looked_up_number_becomes_a_program_with_the_same_result() -> None:
    found = look_up(source("table_1_c1", "650"), EVIDENCE)
    answer = Answer(
        "answered", "", found, None, (), (), program=Program(steps=[], result_kind="number")
    )
    assert " ".join(tokens(answer, EVIDENCE)) == "multiply( 650 const_1 ) EOF"


@pytest.mark.parametrize(
    "answer", [None, Answer("abstained", "", None, "evidence_missing", (), ())]
)
def test_no_answer_is_an_invalid_program(answer: Answer | None) -> None:
    assert tokens(answer, EVIDENCE) == NO_PROGRAM


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("-5 ( 5 )", "-5"), ("( 26 )", "-26"), ("1,234.50", "1234.50"), ("$ 2.5 million", "2.5")],
)
def test_signs_commas_and_scales(raw: str, expected: str) -> None:
    assert number(raw) == expected
