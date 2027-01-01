"""POST /chat: answers a question from one document or from a search, or says why it cannot.

Every question is recorded with its calls and price, also when it fails.
"""

import time
import uuid
from collections.abc import Sequence
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.api.calculate import CalculationOut, ExactValue
from app.api.documents import WITHOUT_NUL
from app.api.model_errors import no_answer, not_configured, search_problem
from app.api.verify import CheckOut
from app.core.errors import ApiError, ErrorResponse
from app.documents.store import get_document
from app.llm.gateway import Budget, BudgetExceeded, CallRecord, ModelUnavailable
from app.retrieval.keyword import IndexNotReady, Scope
from app.retrieval.rerank import RerankerNotReady
from app.workflow.answer import Answer
from app.workflow.find import find_pages
from app.workflow.graph import Found, Tools, run_graph
from app.workflow.store import save_query, total_cost

router = APIRouter(
    responses={status: {"model": ErrorResponse} for status in (404, 422, 503)},
)


QuestionText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=1000, pattern=WITHOUT_NUL),
]


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: QuestionText
    document_ids: list[Annotated[str, Field(max_length=200, pattern=WITHOUT_NUL)]] = Field(
        default=[],
        max_length=1,
        description="One document, or none to search for the best three",
    )
    ticker: Annotated[str | None, Field(max_length=20, pattern=WITHOUT_NUL)] = None
    fiscal_year: Annotated[int | None, Field(ge=1900, le=2100)] = None

    @model_validator(mode="after")
    def filters_need_a_search(self) -> "ChatIn":
        if self.document_ids and (self.ticker is not None or self.fiscal_year is not None):
            raise ValueError("ticker and fiscal_year limit a search, so leave document_ids out")
        return self


class ChatOut(BaseModel):
    query_id: uuid.UUID
    status: Literal["answered", "abstained"]
    answer: str
    reason: Literal["evidence_missing", "calculation_refused", "no_usable_reply"] | None
    calculation: CalculationOut | None
    checks: list[CheckOut] = Field(description="A failed check is a warning. Read its detail")
    documents_read: list[str]
    limitations: list[str]
    cost_usd: ExactValue


@router.post("/chat")
def ask(request: Request, body: ChatIn) -> ChatOut:
    """Let the model plan, let the engine calculate, and cite every number."""
    state = request.app.state
    if state.model is None:
        raise not_configured("Questions need")
    document_id = body.document_ids[0] if body.document_ids else None
    if document_id is not None:
        with state.engine.connect() as connection:
            stored = get_document(connection, document_id)
        if stored is None:
            raise ApiError(404, "document_not_found", "There is no document with this ID.")

    # The connection is back in the pool, because a model can take a minute.
    started = time.perf_counter()
    budget = Budget(state.question_budget)
    found = Found({})

    def find() -> Found:
        nonlocal found
        if document_id is not None and stored is not None:
            found = Found({document_id: stored.evidence})
        else:
            scope = Scope(None, body.ticker, body.fiscal_year)
            found = find_pages(state.engine, state.searcher, body.question, scope, budget)
        return found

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

    try:
        answer = run_graph(body.question, Tools(state.model, find, budget))
    except (IndexNotReady, RerankerNotReady) as error:
        record("failed", ())
        raise search_problem(error) from error
    except BudgetExceeded as error:
        record("failed", found.calls)
        raise no_answer(error) from error
    except ModelUnavailable as error:
        record("failed", (*found.calls, error.call))
        raise no_answer(error) from error
    out = _response(answer, list(found.pages))
    record(answer.status, answer.calls, out)
    return out


def _response(answer: Answer, documents_read: list[str]) -> ChatOut:
    calculation = answer.calculation
    return ChatOut(
        query_id=uuid.uuid4(),
        status=answer.status,
        answer=answer.text,
        reason=answer.reason,
        calculation=CalculationOut.model_validate(calculation) if calculation else None,
        checks=[CheckOut.model_validate(check) for check in answer.checks],
        documents_read=documents_read,
        limitations=list(answer.limitations),
        cost_usd=total_cost(answer.calls),
    )
