"""POST /calculate: runs a typed program or a named formula on stored evidence.

The caller names sources and never sends values, so the result cannot rest on a number that
is not in a document (constitution, rule 3).
"""

from collections.abc import Iterable, Iterator
from decimal import Decimal
from typing import Annotated, Self

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, model_validator

from app.calculation.display import exact
from app.calculation.engine import Calculation, calculate
from app.calculation.formulas import calculate_formula
from app.calculation.program import CalculationError, Operand, Program, ResultKind
from app.core.errors import ApiError, ErrorResponse
from app.documents.store import get_document
from app.normalization.pages import EvidenceUnit

# As text, so that no client rounds it.
ExactValue = Annotated[Decimal, PlainSerializer(exact, str)]

router = APIRouter(responses={422: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})


class FormulaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=50)
    inputs: dict[str, Operand] = Field(max_length=10)


class CalculateIn(BaseModel):
    """Either a program or a formula."""

    model_config = ConfigDict(extra="forbid")

    program: Program | None = None
    formula: FormulaIn | None = None

    @model_validator(mode="after")
    def exactly_one(self) -> Self:
        if (self.program is None) == (self.formula is None):
            raise ValueError("send either a program or a formula")
        return self


class CitationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_id: str
    label: str
    raw: str
    value: ExactValue
    currency: str | None
    unit_multiplier: ExactValue | None


class StepOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    op: str
    value: bool | ExactValue
    currency: str | None
    unit_multiplier: ExactValue | None


class CalculationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    value: bool | ExactValue
    result_kind: ResultKind
    display: str
    currency: str | None
    unit_multiplier: ExactValue | None = Field(
        description="1 for plain numbers and ratios, null when the page does not state the scale"
    )
    formula: str
    steps: list[StepOut]
    citations: list[CitationOut]
    limitations: list[str]


@router.post("/calculate")
def run_calculation(request: Request, body: CalculateIn) -> CalculationOut:
    """Check a calculation, run it with exact decimals, and cite every number it used."""
    evidence = list(_load_evidence(request, _operands(body)))
    try:
        result = _calculate(body, evidence)
    except CalculationError as error:
        place = f"Step {error.step}: " if error.step else ""
        raise ApiError(422, error.code.value, f"{place}{error.message}.") from error
    return CalculationOut.model_validate(result)


def _calculate(body: CalculateIn, evidence: list[EvidenceUnit]) -> Calculation:
    if body.formula:
        return calculate_formula(body.formula.name, body.formula.inputs, evidence)
    assert body.program  # noqa: S101 - the model accepts exactly one of the two
    return calculate(body.program, evidence)


def _operands(body: CalculateIn) -> Iterator[Operand]:
    if body.program:
        for step in body.program.steps:
            yield from step.args
    if body.formula:
        yield from body.formula.inputs.values()


def _load_evidence(request: Request, operands: Iterable[Operand]) -> Iterator[EvidenceUnit]:
    """Every cited page. A page that does not exist is reported by the engine."""
    cited = {(operand.source_id or "").partition("#")[0] for operand in operands}
    # PostgreSQL cannot store the character with code zero, so no page has it in its ID.
    documents = sorted(each for each in cited if each and "\x00" not in each)
    with request.app.state.engine.connect() as connection:
        for document_id in documents:
            stored = get_document(connection, document_id)
            if stored is not None:
                yield from stored.evidence
