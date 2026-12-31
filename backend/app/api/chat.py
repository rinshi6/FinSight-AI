"""POST /chat: answers a question about one document, or says why it cannot.

Every question is recorded with its calls and price, also when it fails.
"""

import time
import uuid
from collections.abc import Sequence
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.api.calculate import CalculationOut, ExactValue
from app.api.documents import WITHOUT_NUL
from app.core.errors import ApiError, ErrorResponse
from app.documents.store import get_document
from app.llm.gateway import Budget, BudgetExceeded, CallRecord
from app.workflow.answer import Answer, ModelUnavailable, answer_question
from app.workflow.store import save_query, total_cost

router = APIRouter(
    responses={status: {"model": ErrorResponse} for status in (404, 422, 503)},
)


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=1000, pattern=WITHOUT_NUL
        ),
    ]
    document_ids: list[Annotated[str, Field(max_length=200, pattern=WITHOUT_NUL)]] = Field(
        min_length=1, max_length=1, description="Exactly one, until search arrives in Phase 7"
    )


class ChatOut(BaseModel):
    query_id: uuid.UUID
    status: Literal["answered", "abstained"]
    answer: str
    reason: Literal["evidence_missing", "calculation_refused", "no_usable_reply"] | None
    calculation: CalculationOut | None
    limitations: list[str]
    cost_usd: ExactValue


@router.post("/chat")
def ask(request: Request, body: ChatIn) -> ChatOut:
    """Let the model plan, let the engine calculate, and cite every number."""
    state = request.app.state
    if state.model is None:
        message = "Questions need an OpenAI key. Set OPENAI_API_KEY in .env and start again."
        raise ApiError(503, "model_not_configured", message)
    document_id = body.document_ids[0]
    with state.engine.connect() as connection:
        stored = get_document(connection, document_id)
    if stored is None:
        raise ApiError(404, "document_not_found", "There is no document with this ID.")

    # The connection is back in the pool, because a model can take a minute.
    started = time.perf_counter()

    def record(status: Any, calls: Sequence[CallRecord], out: ChatOut | None = None) -> None:
        with state.engine.begin() as connection:
            save_query(
                connection,
                question=body.question,
                document_id=document_id,
                status=status,
                answer=out.model_dump(mode="json", exclude={"query_id"}) if out else None,
                calls=calls,
                latency_ms=round((time.perf_counter() - started) * 1000),
                query_id=out.query_id if out else None,
            )

    budget = Budget(state.question_budget)
    try:
        answer = answer_question(state.model, body.question, document_id, stored.evidence, budget)
    except BudgetExceeded as error:
        record("failed", ())
        message = "This question could cost more than its limit, so it was not asked."
        raise ApiError(503, "budget_exceeded", message) from error
    except ModelUnavailable as error:
        record("failed", (error.call,))
        message = "The language model did not answer. Try again later."
        raise ApiError(503, "model_unavailable", message) from error
    out = _response(answer)
    record(answer.status, answer.calls, out)
    return out


def _response(answer: Answer) -> ChatOut:
    calculation = answer.calculation
    return ChatOut(
        query_id=uuid.uuid4(),
        status=answer.status,
        answer=answer.text,
        reason=answer.reason,
        calculation=CalculationOut.model_validate(calculation) if calculation else None,
        limitations=list(answer.limitations),
        cost_usd=total_cost(answer.calls),
    )
