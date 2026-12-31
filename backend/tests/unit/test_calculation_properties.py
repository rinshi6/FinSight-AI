"""Rules that must hold for every input, not only for our examples (AC-3)."""

from decimal import Decimal

from app.calculation.engine import calculate
from app.calculation.program import (
    CONSTANTS,
    OPERATIONS,
    CalculationError,
    Operand,
    Program,
    Step,
)
from app.normalization.numbers import find_numbers
from app.normalization.pages import EvidenceUnit
from hypothesis import given
from hypothesis import strategies as st

AMOUNTS = st.decimals(min_value=-(10**9), max_value=10**9, places=2, allow_nan=False)


def sentences(*values: Decimal) -> list[EvidenceUnit]:
    texts = [
        f"it was {value} ( {abs(value)} )" if value < 0 else f"it was {value}" for value in values
    ]
    return [
        EvidenceUnit(f"doc#text_{i}", "text", text, tuple(find_numbers(text)))
        for i, text in enumerate(texts)
    ]


def source(index: int, value: Decimal) -> Operand:
    return Operand(kind="source", source_id=f"doc#text_{index}", raw=str(value))


def last(index: int) -> Operand:
    return Operand(kind="step", raw=f"#{index}")


def run(evidence: list[EvidenceUnit], *steps: Step) -> Decimal | bool:
    return calculate(Program(steps=list(steps), result_kind="number"), evidence).value


@given(AMOUNTS, AMOUNTS)
def test_add_ignores_the_order(a: Decimal, b: Decimal) -> None:
    evidence = sentences(a, b)
    x, y = source(0, a), source(1, b)

    assert run(evidence, Step(op="add", args=[x, y])) == run(evidence, Step(op="add", args=[y, x]))


@given(AMOUNTS, AMOUNTS)
def test_subtracting_what_was_added_gives_the_start_value(a: Decimal, b: Decimal) -> None:
    x, y = source(0, a), source(1, b)
    back = run(sentences(a, b), Step(op="add", args=[x, y]), Step(op="subtract", args=[last(0), y]))

    assert back == a  # exactly, which floats cannot promise


VALUES = [Decimal("650.10"), Decimal(-5), Decimal(0), Decimal(10**9)]
OPERANDS = st.one_of(
    st.sampled_from([source(i, value) for i, value in enumerate(VALUES)]),
    st.sampled_from(sorted(CONSTANTS)).map(lambda c: Operand(kind="constant", raw=str(c))),
    st.integers(0, 6).map(last),
    st.builds(
        Operand,
        kind=st.sampled_from(["source", "constant", "step"]),
        raw=st.text(max_size=8),
        source_id=st.none() | st.text(max_size=8),
    ),
)
STEPS = st.builds(
    Step,
    op=st.sampled_from([*OPERATIONS, "eval"]),
    args=st.lists(OPERANDS, min_size=1, max_size=3) | st.lists(OPERANDS, min_size=2, max_size=2),
)
PROGRAMS = st.builds(
    Program,
    steps=st.lists(STEPS, max_size=6),
    result_kind=st.sampled_from(["number", "ratio", "boolean"]),
)


@given(PROGRAMS)
def test_any_program_gives_a_finite_result_or_a_typed_error(program: Program) -> None:
    try:
        result = calculate(program, sentences(*VALUES))
    except CalculationError:
        return
    assert isinstance(result.value, bool) or result.value.is_finite()
    assert result.display
