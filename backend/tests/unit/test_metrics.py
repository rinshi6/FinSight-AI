"""Answer match and its near misses, by hand-checked examples."""

from decimal import Decimal

import pytest
from app.evaluation.metrics import Category, interval, judge

D = Decimal


@pytest.mark.parametrize(
    ("answer", "expected", "category"),
    [
        (D("0.236"), 0.23577, Category.CORRECT),  # printed as 23.6%
        (D("0.23577"), 0.23577, Category.CORRECT),
        (D("94"), 94.0, Category.CORRECT),
        (D("0"), 0.0, Category.CORRECT),
        (D("-0.0412"), -0.04121, Category.CORRECT),
        (D("0.24"), 0.23577, Category.WRONG),  # 1.8% off
        (D("0.0001"), 0.0, Category.WRONG),
        (D("0"), 0.004, Category.WRONG),
        (D("23.577"), 0.23577, Category.SCALE),
        (D("0.0023577"), 0.23577, Category.SCALE),
        (D("5829000"), 5829.0, Category.SCALE),
        (D("5.829"), 5829.0, Category.SCALE),
        (D("-0.23577"), 0.23577, Category.SIGN),
        (D("-23.577"), 0.23577, Category.WRONG),  # two mistakes at once
        (True, "yes", Category.CORRECT),
        (False, "no", Category.CORRECT),
        (True, "no", Category.WRONG),
        (True, 1.0, Category.WRONG),
        (D("1"), "yes", Category.WRONG),
        (None, 5.0, Category.NO_ANSWER),
    ],
)
def test_category(answer: Decimal | bool | None, expected: float | str, category: Category) -> None:
    assert judge(answer, expected) is category


def test_interval() -> None:
    # Wilson's interval for 70 of 100, checked against a statistics textbook formula.
    low, high = interval(70, 100)

    assert (round(low, 3), round(high, 3)) == (0.604, 0.781)
    assert interval(0, 10)[0] == 0
    assert interval(10, 10)[1] == pytest.approx(1)
