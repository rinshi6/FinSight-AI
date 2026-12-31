"""Our own metric, answer match. It works for systems that return no program.

It is not one of FinQA's official scores and never stands in the same column (rule 10).
"""

from decimal import Decimal
from enum import StrEnum
from math import sqrt

TOLERANCE = Decimal("0.005")  # 0.5%, so 23.6% matches 0.23577
FACTORS = [Decimal(10) ** power for power in (-9, -6, -3, -2, 2, 3, 6, 9)]


class Category(StrEnum):
    CORRECT = "correct"
    SCALE = "wrong scale"  # right except for a factor such as 100 or 1,000
    SIGN = "wrong sign"
    WRONG = "wrong"
    NO_ANSWER = "no answer"  # an abstention or a failed call


def judge(answer: Decimal | bool | None, expected: float | str) -> Category:
    """Compare with FinQA's stored result. Everything except CORRECT counts as wrong."""
    if answer is None:
        return Category.NO_ANSWER
    if isinstance(answer, bool) or isinstance(expected, str):
        same = isinstance(answer, bool) and expected == ("yes" if answer else "no")
        return Category.CORRECT if same else Category.WRONG
    gold = Decimal(str(expected))
    if _close(answer, gold):
        return Category.CORRECT
    if any(_close(answer * factor, gold) for factor in FACTORS):
        return Category.SCALE
    return Category.SIGN if _close(-answer, gold) else Category.WRONG


def _close(answer: Decimal, gold: Decimal) -> bool:
    return abs(answer - gold) <= abs(gold) * TOLERANCE


def interval(correct: int, total: int) -> tuple[float, float]:
    """Wilson's 95% interval: how far luck could have moved the share of correct answers."""
    z = 1.959964
    share = correct / total
    middle = share + z**2 / (2 * total)
    spread = z * sqrt(share * (1 - share) / total + z**2 / (4 * total**2))
    scale = 1 + z**2 / total
    return max(0.0, (middle - spread) / scale), min(1.0, (middle + spread) / scale)
