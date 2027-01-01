"""POST /verify: checks a program, and a number that somebody claims, against the documents."""

from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.api.calculate import CalculationOut, load_evidence
from app.calculation.engine import calculate
from app.calculation.program import CalculationError, Program
from app.core.errors import ErrorResponse
from app.normalization.numbers import Number, read_cell
from app.verification.checks import HARD, Check, check_claim, verify

router = APIRouter(responses={422: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})


def _one_number(text: str) -> str:
    if not isinstance(read_cell(text), Number):
        raise ValueError('write one number, such as "$ 1.2 billion" or "30%"')
    return text


class VerifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    program: Program
    question: str | None = Field(
        default=None, max_length=1000, description="Adds checks such as the year"
    )
    claimed: Annotated[str, Field(max_length=100), AfterValidator(_one_number)] | None = Field(
        default=None, description='The number in a report, such as "$ 1.2 billion"'
    )


class CheckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    passed: bool
    detail: str


class VerifyOut(BaseModel):
    passed: bool
    checks: list[CheckOut]
    calculation: CalculationOut | None


@router.post("/verify")
def check_program(request: Request, body: VerifyIn) -> VerifyOut:
    """Read the sources again, calculate twice, and compare with the question and the claim."""
    operands = [operand for step in body.program.steps for operand in step.args]
    evidence = list(load_evidence(request, operands))
    try:
        result = calculate(body.program, evidence)
    except CalculationError as error:
        place = f"Step {error.step}: " if error.step else ""
        refused = Check("calculation", False, f"{place}{error.message}.")
        return VerifyOut(passed=False, checks=[CheckOut.model_validate(refused)], calculation=None)
    checks = list(verify(body.question or "", body.program, result, evidence))
    if not body.question:
        checks = [check for check in checks if check.name in HARD]
    claimed = read_cell(body.claimed) if body.claimed is not None else None
    if isinstance(claimed, Number):
        checks.append(check_claim(claimed, result))
    return VerifyOut(
        passed=all(check.passed for check in checks),
        checks=[CheckOut.model_validate(check) for check in checks],
        calculation=CalculationOut.model_validate(result),
    )
