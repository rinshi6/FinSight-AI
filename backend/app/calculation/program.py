"""A calculation as data: typed steps that Python checks and runs (constitution, rule 5)."""

from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MAX_STEPS = 20
TABLE_OPERATIONS = ("table_sum", "table_average", "table_max", "table_min")
OPERATIONS = ("add", "subtract", "multiply", "divide", "exp", "greater", *TABLE_OPERATIONS)

# Numbers that need no source: small counts, months, days, and powers of ten.
CONSTANTS = frozenset(
    Decimal(n)
    for n in (-1, *range(1, 13), 100, 365, 1000, 10_000, 100_000, 1_000_000, 1_000_000_000)
)

ResultKind = Literal["number", "ratio", "boolean"]


class ErrorCode(StrEnum):
    UNKNOWN_OPERATION = "unknown_operation"
    INVALID_ARGUMENTS = "invalid_arguments"
    BAD_REFERENCE = "bad_reference"
    MISSING_OPERAND = "missing_operand"
    OPERAND_MISMATCH = "operand_mismatch"
    CONSTANT_NOT_APPROVED = "constant_not_approved"
    UNIT_MISMATCH = "unit_mismatch"
    CURRENCY_MISMATCH = "currency_mismatch"
    SCALE_ERROR = "scale_error"
    PERIOD_MISMATCH = "period_mismatch"
    DIVISION_BY_ZERO = "division_by_zero"
    NOT_A_NUMBER = "not_a_number"
    WRONG_RESULT_KIND = "wrong_result_kind"


class CalculationError(Exception):
    """The calculation is refused. The message is meant for the user and for a retry."""

    def __init__(self, code: ErrorCode, message: str, step: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.step = step  # counted from 1


class Operand(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["source", "constant", "step"]
    # The number as printed, "100", or "#0" for the first step.
    raw: str = Field(max_length=100)
    source_id: str | None = Field(
        default=None, max_length=200
    )  # a cell, a sentence, or a row for table operations


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    op: str  # not limited here, so that the engine can report an unknown one by its code
    args: list[Operand] = Field(max_length=10)


class Program(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    steps: list[Step] = Field(max_length=100)  # the engine allows fewer, with its own error
    result_kind: ResultKind
