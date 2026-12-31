"""The benchmark executor follows the official script, including its odd rules (AC-1, AC-3)."""

import pytest
from app.evaluation.benchmark import (
    OPERATIONS,
    BenchmarkStep,
    InvalidProgram,
    execute,
    format_program,
    parse,
)
from hypothesis import given
from hypothesis import strategies as st

TABLE = (
    ("", "2009", "2008"),
    ("revenue", "$ 650", "$ 500"),
    ("loss", "$ -5 ( 5 )", "-7 ( 7 )"),
    ("share", "10% ( 10 % )", "20% ( 20 % )"),
    ("gaps", "-", "3"),
    ("total", "1", "1"),
    ("total", "1,000", "2,000"),
)


def run(text: str) -> float | str:
    return execute(parse(text), TABLE)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("subtract(650, 500), divide(#0, 500)", 0.3),
        ("add(1,000, 5%)", 1000.05),
        ("multiply(const_m1, const_100)", -100.0),
        ("exp(4, 0.5)", 2.0),
        ("greater(2, 1)", "yes"),
        ("greater(1, 1)", "no"),
        ("divide(1, 3)", 0.33333),
        ("table_sum(revenue, none)", 1150.0),
        ("table_min(loss, none)", -7.0),
        ("table_max(share, none)", 0.2),
        ("table_average(total, none)", 1500.0),  # the last of two rows with this name
        ("table_sum(revenue, none), divide(#0, const_2)", 575.0),
    ],
)
def test_result(text: str, expected: float | str) -> None:
    assert run(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        "subtract(1, 2) and more",
        "subtract(1)",
        "subtract(1, 2, 3)",
        "power(1, 2)",
        "add(1, 2",
        "add(#0, 1)",
        "add(#1, 1), add(1, 1)",
        "add(1, two)",
        "add(1, const_x)",
        "divide(1, 0)",
        "exp(10, 1000)",
        "exp(-8, 0.5)",
        "greater(2, 1), add(#0, 1)",
        "table_sum(gaps, none)",
        "table_sum(unknown, none)",
    ],
)
def test_invalid_program_is_refused(text: str) -> None:
    with pytest.raises(InvalidProgram):
        run(text)


# Everything that can stand in an argument: no brackets, and no ", " which separates two.
ARGUMENTS = st.text(
    st.characters(codec="utf-8", exclude_characters="(),", exclude_categories=["C", "Z"]),
    min_size=1,
    max_size=20,
)
STEPS = st.builds(BenchmarkStep, st.sampled_from(OPERATIONS), ARGUMENTS, ARGUMENTS)


@given(st.lists(STEPS, min_size=1, max_size=8))
def test_a_program_survives_writing_and_reading(steps: list[BenchmarkStep]) -> None:
    assert parse(format_program(steps)) == tuple(steps)


@given(st.text(max_size=60))
def test_any_text_is_read_or_refused(text: str) -> None:
    try:
        steps = parse(text)
    except InvalidProgram:
        return
    assert format_program(steps) == text
