"""Values with units, and what each operation does to them.

A page often says "in millions" once, or not at all. So a scale can be unknown (None), and an
unknown scale is never taken to be equal to a known one: that guess can be wrong by 1,000 times.
"""

from dataclasses import dataclass, replace
from decimal import Context, Decimal, DivisionByZero, InvalidOperation, Overflow, Underflow

from app.calculation.program import CalculationError, ErrorCode

ONE = Decimal(1)
HUNDRED = Decimal(100)
CONVERSION = Decimal(1000)  # constants from here on are used to convert units
MAX_EXPONENT = 100

# More digits than any input needs, and an early stop for numbers that explode.
CONTEXT = Context(
    prec=50,
    Emax=200,
    Emin=-200,
    traps=[DivisionByZero, InvalidOperation, Overflow, Underflow],
)


@dataclass(frozen=True)
class Quantity:
    value: Decimal
    currency: str | None = None
    scale: Decimal | None = ONE  # None means that the page does not state it
    is_constant: bool = False
    is_percent: bool = False  # printed with "%", and already stored as a fraction
    # An amount divided by one without a printed currency. It may be a ratio or a price.
    may_be_ratio: bool = False


def add(a: Quantity, b: Quantity) -> Quantity:
    return _sum(a, b, CONTEXT.add(a.value, _converted(a, b)))


def subtract(a: Quantity, b: Quantity) -> Quantity:
    return _sum(a, b, CONTEXT.subtract(a.value, _converted(a, b)))


def is_greater(a: Quantity, b: Quantity) -> bool:
    return a.value > _converted(a, b)


def multiply(a: Quantity, b: Quantity) -> Quantity:
    _refuse_double_conversion(a, b)
    if a.currency and b.currency:
        raise CalculationError(ErrorCode.UNIT_MISMATCH, "Two amounts of money cannot be multiplied")
    if a.scale is None or b.scale is None:
        known = a.scale if b.scale is None else b.scale
        scale = None if known in (None, ONE) else known
    else:
        scale = CONTEXT.multiply(a.scale, b.scale)
    return Quantity(
        CONTEXT.multiply(a.value, b.value),
        a.currency or b.currency,
        scale,
        is_constant=a.is_constant and b.is_constant,
        may_be_ratio=a.may_be_ratio or b.may_be_ratio,
    )


def divide(a: Quantity, b: Quantity) -> Quantity:
    _refuse_double_conversion(a, b)
    if a.currency and b.currency and a.currency != b.currency:
        raise _currencies_differ(a, b)
    if b.value == 0:
        raise CalculationError(ErrorCode.DIVISION_BY_ZERO, "The denominator is zero")

    value, currency = a.value, None if b.currency else a.currency
    may_be_ratio = a.may_be_ratio
    scale: Decimal | None
    if a.scale is None and b.scale is None:
        scale = ONE  # assumed to be equal, which the engine reports
        may_be_ratio = True
    elif b.scale == ONE:
        scale = a.scale
    elif a.scale is None and b.scale is not None:
        scale = CONTEXT.divide(ONE, b.scale)
    elif b.scale is None:
        scale = None if a.scale == ONE else a.scale
    else:
        assert a.scale is not None and b.scale is not None  # noqa: S101 - for mypy
        value, scale = CONTEXT.multiply(value, CONTEXT.divide(a.scale, b.scale)), ONE
        if a.scale == b.scale:
            currency = None  # millions of dollars by millions, with "$" printed only once
    return Quantity(
        CONTEXT.divide(value, b.value),
        currency,
        scale,
        is_constant=a.is_constant and b.is_constant,
        may_be_ratio=may_be_ratio,
    )


def power(a: Quantity, b: Quantity) -> Quantity:
    if a.currency or b.currency or a.scale != ONE or b.scale not in (ONE, None):
        raise CalculationError(ErrorCode.UNIT_MISMATCH, "A power needs plain numbers without units")
    if abs(b.value) > MAX_EXPONENT:
        raise CalculationError(
            ErrorCode.NOT_A_NUMBER, f"The exponent is beyond {MAX_EXPONENT} or -{MAX_EXPONENT}"
        )
    return Quantity(CONTEXT.power(a.value, b.value), is_constant=a.is_constant and b.is_constant)


def _converted(a: Quantity, b: Quantity) -> Decimal:
    """The value of b in the scale of a, or an error if the two do not belong together."""
    if a.currency and b.currency and a.currency != b.currency:
        raise _currencies_differ(a, b)
    if a.scale == b.scale:
        return b.value
    if a.scale is None or b.scale is None:
        if a.is_constant or b.is_constant:
            return b.value
        raise CalculationError(
            ErrorCode.UNIT_MISMATCH,
            "One value has a known scale or is a ratio, and the page does not state the scale "
            "of the other",
        )
    for quantity in (a, b):
        if quantity.scale == ONE and not quantity.currency:
            raise CalculationError(
                ErrorCode.UNIT_MISMATCH,
                "A plain number, ratio or percentage does not match a value in "
                "thousands, millions or billions",
            )
    return CONTEXT.multiply(b.value, CONTEXT.divide(b.scale, a.scale))


def _sum(a: Quantity, b: Quantity, value: Decimal) -> Quantity:
    return Quantity(
        value,
        a.currency or b.currency,
        b.scale if a.is_constant else a.scale,
        is_constant=a.is_constant and b.is_constant,
        may_be_ratio=a.may_be_ratio or b.may_be_ratio,
    )


def _refuse_double_conversion(a: Quantity, b: Quantity) -> None:
    for constant, other in ((a, b), (b, a)):
        if not constant.is_constant:
            continue
        if abs(constant.value) >= CONVERSION and other.scale not in (ONE, None):
            raise CalculationError(
                ErrorCode.SCALE_ERROR,
                "The scale of this value is known, so it must not be converted by hand",
            )
        if constant.value == HUNDRED and other.is_percent:
            raise CalculationError(
                ErrorCode.SCALE_ERROR,
                "A percentage is already stored as a fraction, so 21% is 0.21",
            )


def _currencies_differ(a: Quantity, b: Quantity) -> CalculationError:
    return CalculationError(
        ErrorCode.CURRENCY_MISMATCH, f"The currencies {a.currency} and {b.currency} differ"
    )


def average(total: Quantity, count: int) -> Quantity:
    return replace(total, value=CONTEXT.divide(total.value, Decimal(count)))
