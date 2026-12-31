"""Results as text. The only place that rounds or multiplies by 100 (constitution, rule 4)."""

from decimal import ROUND_HALF_UP, Context, Decimal
from typing import Literal

Style = Literal["number", "percent", "times"]

SCALE_WORDS = {
    Decimal(10**3): " thousand",
    Decimal(10**6): " million",
    Decimal(10**9): " billion",
    Decimal(10**12): " trillion",
}
CENT = Decimal("0.01")
WIDE = Context(prec=500)  # enough for the largest result the engine allows


def as_text(
    value: Decimal | bool,
    style: Style = "number",
    currency: str | None = None,
    scale: Decimal | None = None,
) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if style == "percent":
        return f"{_rounded(WIDE.scaleb(value, 2))}%"
    if style == "times":
        return f"{_rounded(value)}x"
    word = ""
    if scale is not None:
        if scale in SCALE_WORDS:
            word = SCALE_WORDS[scale]
        else:
            value = WIDE.multiply(value, scale)
    sign = "-" if value < 0 else ""
    return f"{sign}{currency + ' ' if currency else ''}{_rounded(abs(value))}{word}"


def exact(value: Decimal) -> str:
    """Every digit, never as 1E-7, and without zeros at the end."""
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def exact_percent(value: Decimal) -> str:
    return f"{exact(WIDE.scaleb(value, 2))}%"


def _rounded(value: Decimal) -> str:
    """Two decimal places, or three digits for a number that would become 0.00."""
    if value and abs(value) < CENT:
        rounded = Context(prec=3, rounding=ROUND_HALF_UP).plus(value)
    else:
        rounded = value.quantize(CENT, rounding=ROUND_HALF_UP, context=WIDE)
    text = format(rounded, ",f")
    text = text.rstrip("0").rstrip(".") if "." in text else text
    return "0" if text in ("-0", "") else text
