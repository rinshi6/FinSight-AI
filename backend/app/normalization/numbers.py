"""Finds numbers in FinQA text and says exactly what each one means, or that it is unclear.

FinQA's text was cleaned by a program that left its own marks. Negative numbers and
percentages are written twice, as in "-5 ( 5 )", and some symbols became their character
codes: a euro sign is "20ac", a pound sign "a3", a fixed space "a0" and a long dash "2014".
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


@dataclass(frozen=True)
class Number:
    raw: str
    start: int  # position in the text
    value: Decimal  # percentages as fractions
    is_percent: bool = False
    currency: str | None = None
    unit_multiplier: Decimal | None = None  # recorded, never multiplied into the value
    unit_source: str | None = None  # evidence ID of the words that state the scale
    may_be_dash: bool = False  # 2013 and 2014 can be a damaged dash


class NoValue(StrEnum):
    """Why a cell has no value."""

    EMPTY = "empty"
    DASH = "dash"
    TEXT = "text"  # words, with or without a number among them
    SEVERAL = "several numbers"
    UNCLEAR = "unclear"


SCALES = {
    "thousand": Decimal(10**3),
    "million": Decimal(10**6),
    "billion": Decimal(10**9),
    "trillion": Decimal(10**12),
}
DAMAGED_CURRENCY = {"20ac": "€", "a3": "£"}
DAMAGED_DASHES = ("2013", "2014")

DIGITS = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+"
SCALE = r"(?:\ (?:a0)?(?P<scale>thousand|million|billion|trillion)\b)?"

# Spaces are written as "\ " because re.VERBOSE ignores plain ones.
NUMBER = re.compile(
    rf"""
    (?:(?<![\w.])|(?<=\ba0))                # not inside a word or another number
    (?!201[cd]|2019[a-z])                   # damaged quote marks and apostrophes
    (?:
        (?P<currency_a>[$€£])\ \(\ (?P<negative_a>{DIGITS})\ \)       # $ ( 17 )
      | \(\ (?P<negative_b>{DIGITS})\ \)\ %\ \(\ \ %\ \)              # ( 21 ) % (  % )
      | (?P<currency_b>
            [$€£]\ ?
          | 20ac(?=\d)
          | a3(?=[\d.]+\ (?:million|billion))   # without a scale it may be a name: a340
        )?
        (?P<sign>(?<![\w.%)])-|\+)?             # in "43%-83%" the "-" is not a minus
        (?P<digits>{DIGITS})
        (?:
            (?P<percent>
                \ ?%(?:\ \(\ [+-]?(?P=digits)\ ?%\ \)|\ \(\ \ %\ \))?
              | \ (?:a0)?percent(?:age\ points?)?\b
            )
          | (?(sign)\ \(\ (?P=digits)\ \)|(?!))   # the repeat in "-5 ( 5 )"
        )?
    )
    (?!\d)
    {SCALE}
    """,
    re.VERBOSE,
)

# In a sentence "( 26 )" can be a note number, so brackets alone mean minus only when they
# fill the whole cell.
NEGATIVE_CELL = re.compile(
    rf"""
    \(\ (?:(?P<currency>[$€£])\ )?(?P<digits>{DIGITS})
        (?P<percent>%(?:\ \(\ (?P=digits)\ %\ \))?)?\ \)               # ( 26 ), ( $ 26 )
  | -\ (?P<spaced>{DIGITS})%\ \(\ (?P=spaced)\ %\ \)                   # - 69% ( 69 % )
    """,
    re.VERBOSE,
)


def find_numbers(text: str) -> list[Number]:
    """Every number in a text, in order."""
    return [_from_match(match) for match in NUMBER.finditer(text)]


def read_cell(text: str) -> Number | NoValue:
    """The cell's value if the whole cell is one number, otherwise the reason it has none."""
    content = text.strip()
    start = text.find(content)
    if not content:
        return NoValue.EMPTY
    if not re.search(r"\w", content):
        return NoValue.DASH if "-" in content else NoValue.TEXT
    if not re.search(r"\d", content):
        return NoValue.TEXT

    if match := NEGATIVE_CELL.fullmatch(content):
        digits = match["digits"] or match["spaced"]
        is_percent = bool(match["percent"] or match["spaced"])
        return Number(
            raw=content,
            start=start,
            value=-_decimal(digits, is_percent),
            is_percent=is_percent,
            currency=match["currency"],
            may_be_dash=_may_be_dash(digits, is_percent),
        )

    numbers = find_numbers(text)
    if not numbers:
        return NoValue.UNCLEAR
    if len(numbers) > 1:
        return NoValue.SEVERAL
    return numbers[0] if numbers[0].raw == content else NoValue.TEXT


def _from_match(match: re.Match[str]) -> Number:
    in_brackets = match["negative_a"] or match["negative_b"]
    digits = in_brackets or match["digits"]
    is_percent = bool(match["percent"] or match["negative_b"])
    value = _decimal(digits, is_percent)
    currency = (match["currency_a"] or match["currency_b"] or "").strip()
    return Number(
        raw=match[0],
        start=match.start(),
        value=-value if in_brackets or match["sign"] == "-" else value,
        is_percent=is_percent,
        currency=DAMAGED_CURRENCY.get(currency, currency) or None,
        unit_multiplier=SCALES[match["scale"]] if match["scale"] else None,
        may_be_dash=_may_be_dash(digits, is_percent),
    )


def _may_be_dash(digits: str, is_percent: bool) -> bool:
    """A dash can also be stuck to a percentage: "20143.28%" is probably a dash and 3.28%."""
    return digits in DAMAGED_DASHES or (is_percent and digits.startswith(DAMAGED_DASHES))


def _decimal(digits: str, is_percent: bool) -> Decimal:
    value = Decimal(digits.replace(",", ""))
    return value.scaleb(-2) if is_percent else value
