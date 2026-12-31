"""Every number shape in FinQA has one meaning, and unclear text has none (AC-10)."""

from decimal import Decimal

import pytest
from app.normalization.numbers import NoValue, Number, find_numbers, read_cell


@pytest.mark.parametrize(
    ("text", "value", "is_percent", "currency"),
    [
        # The five shapes that cover 94% of body cells.
        ("64.8", "64.8", False, None),
        ("$ 11695", "11695", False, "$"),
        ("-19830 ( 19830 )", "-19830", False, None),
        ("23.6% ( 23.6 % )", "0.236", True, None),
        ("$ -118015 ( 118015 )", "-118015", False, "$"),
        # Other ways to write a negative number.
        ("( 26 )", "-26", False, None),
        ("$ ( 275 )", "-275", False, "$"),
        ("( $ 41317 )", "-41317", False, "$"),
        ("( 21 ) % (  % )", "-0.21", True, None),
        ("( 1.0% ( 1.0 % ) )", "-0.01", True, None),
        ("- 69% ( 69 % )", "-0.69", True, None),
        ("-32.91% ( -32.91 % )", "-0.3291", True, None),
        # Other percentages.
        ("2 % (  % )", "0.02", True, None),
        ("+39% ( +39 % )", "0.39", True, None),
        ("34.2 percent", "0.342", True, None),
        ("20 a0percent", "0.20", True, None),
        # Other details.
        (".5", "0.5", False, None),
        ("$ 2,013", "2013", False, "$"),
        ("20ac750", "750", False, "€"),
        ("  7 ", "7", False, None),
    ],
)
def test_cell_with_one_number(
    text: str, value: str, is_percent: bool, currency: str | None
) -> None:
    number = read_cell(text)

    assert isinstance(number, Number)
    assert number.value == Decimal(value)
    assert (number.is_percent, number.currency) == (is_percent, currency)
    assert number.raw == text.strip()


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("", NoValue.EMPTY),
        ("  ", NoValue.EMPTY),
        ("-", NoValue.DASH),
        ("$ -", NoValue.DASH),
        ("--", NoValue.DASH),
        ("- % (  % )", NoValue.DASH),
        ("n/a", NoValue.TEXT),
        ("*", NoValue.TEXT),
        ("3 years", NoValue.TEXT),
        ("december 2003", NoValue.TEXT),
        ("1269242 ( c )", NoValue.TEXT),
        ("0.22% ( 0.22 % ) - 0.23% ( 0.23 % )", NoValue.SEVERAL),
        ("2024-2035", NoValue.SEVERAL),
        ("2018 2013 2025", NoValue.SEVERAL),
        ("2022 ( 2 )", NoValue.SEVERAL),
        ("nm10.0", NoValue.UNCLEAR),
    ],
)
def test_cell_without_one_clear_number(text: str, reason: NoValue) -> None:
    assert read_cell(text) is reason


@pytest.mark.parametrize(
    ("text", "values"),
    [
        ("rose from $ 5.2 to $ 6.1 .", ["5.2", "6.1"]),
        ("$ 20 and $ ( 17 ) , respectively", ["20", "-17"]),
        ("a loss ( see note 7 ) of 12", ["7", "12"]),
        ("( 26 ) see the notes", ["26"]),  # a note number, not minus 26
        ("29 2 ( 2 ) cash", ["29", "2", "2"]),
        ("between 43%-83% of sales", ["0.43", "0.83"]),  # a range, not minus 83%
        ("fiscal 2009-2018", ["2009", "2018"]),
        ("until 2021.we plan", ["2021"]),
        ("december a031 , 2017", ["31", "2017"]),
        ("the r2 acquisition", []),
    ],
)
def test_numbers_in_a_sentence(text: str, values: list[str]) -> None:
    assert [number.value for number in find_numbers(text)] == [Decimal(value) for value in values]


@pytest.mark.parametrize("text", ["201cour business 201d", "the company 2019s assets"])
def test_damaged_quote_marks_are_not_numbers(text: str) -> None:
    assert find_numbers(text) == []


@pytest.mark.parametrize(
    ("text", "value", "currency", "multiplier"),
    [
        ("$ 15.2 million", "15.2", "$", 10**6),
        ("$ 1.38 trillion", "1.38", "$", 10**12),
        ("$ 4.7 a0million", "4.7", "$", 10**6),
        ("322285 thousand", "322285", None, 10**3),
        ("$ ( 0.2 ) million", "-0.2", "$", 10**6),
        ("20ac6.7 billion", "6.7", "€", 10**9),
        ("a350.0 million", "50.0", "£", 10**6),
        ("15.2", "15.2", None, None),
    ],
)
def test_scale_is_kept_beside_the_value(
    text: str, value: str, currency: str | None, multiplier: int | None
) -> None:
    [number] = find_numbers(text)

    assert (number.value, number.currency) == (Decimal(value), currency)
    assert number.unit_multiplier == multiplier


def test_an_airbus_is_not_forty_pounds() -> None:
    """The pound sign became "a3", which is also how some names start."""
    assert find_numbers("the a340 fleet") == []


@pytest.mark.parametrize(
    "text", ["2013", "$ 2014", "was 2014 in total", "20143.28% ( 20143.28 % )"]
)
def test_possible_dash_is_marked(text: str) -> None:
    assert [number.may_be_dash for number in find_numbers(text)] == [True]


@pytest.mark.parametrize("text", ["2012", "$ 2,014.5", "20145"])
def test_other_numbers_are_not_marked(text: str) -> None:
    assert [number.may_be_dash for number in find_numbers(text)] == [False]


def test_each_number_points_to_its_place() -> None:
    text = "net loss was $ -5 ( 5 ) in 2012 , or 3% ( 3 % ) of sales"

    numbers = find_numbers(text)

    assert [number.raw for number in numbers] == ["$ -5 ( 5 )", "2012", "3% ( 3 % )"]
    for number in numbers:
        assert text[number.start :].startswith(number.raw)


def test_values_are_exact() -> None:
    [first, second] = find_numbers("10% ( 10 % ) and 20% ( 20 % )")

    assert str(first.value + second.value) == "0.30"  # floats give 0.30000000000000004
