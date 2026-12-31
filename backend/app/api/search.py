"""POST /search: the sentences and table rows that fit a question best."""

from typing import Annotated, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from app.api.calculate import ExactValue
from app.api.chat import QuestionText
from app.api.documents import WITHOUT_NUL
from app.api.model_errors import no_answer, not_configured
from app.core.errors import ApiError, ErrorResponse
from app.documents.store import document_exists
from app.llm.gateway import BudgetExceeded, ModelUnavailable
from app.retrieval.keyword import IndexNotReady, Scope
from app.retrieval.rerank import RerankerNotReady
from app.retrieval.search import Method, ModelNotConfigured
from app.workflow.store import save_call, total_cost

router = APIRouter(responses={status: {"model": ErrorResponse} for status in (404, 422, 503)})


class SearchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: QuestionText
    method: Method = Field(
        description="keyword: shared words, free. semantic: similar meaning, needs an API key. "
        "hybrid: both combined. reranked: hybrid, then a local model reads the best 30"
    )
    limit: int = Field(default=5, ge=1, le=20)
    document_id: Annotated[str | None, Field(max_length=200, pattern=WITHOUT_NUL)] = None
    ticker: Annotated[str | None, Field(max_length=20, pattern=WITHOUT_NUL)] = None
    fiscal_year: Annotated[int | None, Field(ge=1900, le=2100)] = None


class HitOut(BaseModel):
    rank: int
    score: float = Field(description="Only comparable with other scores of the same search")
    id: str
    document_id: str
    kind: Literal["text", "table_row"]
    text: str


class SearchOut(BaseModel):
    method: Method
    items: list[HitOut]
    cost_usd: ExactValue


@router.post("/search")
def search(request: Request, body: SearchIn) -> SearchOut:
    """Rank evidence by shared words, by meaning, or by both, within an optional scope."""
    state = request.app.state
    if body.document_id is not None:
        with state.engine.connect() as connection:
            if not document_exists(connection, body.document_id):
                raise ApiError(404, "document_not_found", "There is no document with this ID.")
    scope = Scope(body.document_id, body.ticker, body.fiscal_year)
    try:
        found = state.searcher.search(body.question, body.method, scope, body.limit)
    except ModelNotConfigured as error:
        raise not_configured("Meaning search needs") from error
    except IndexNotReady as error:
        message = "The search index is not complete. Run scripts/database.py load and embed.py."
        raise ApiError(503, "index_not_ready", message) from error
    except RerankerNotReady as error:
        message = "The reranking model is not usable. Run scripts/download_reranker.py."
        raise ApiError(503, "reranker_not_ready", message) from error
    except (BudgetExceeded, ModelUnavailable) as error:
        if isinstance(error, ModelUnavailable):
            with state.engine.begin() as connection:
                save_call(connection, error.call)
        raise no_answer(error) from error
    if found.call:
        with state.engine.begin() as connection:
            save_call(connection, found.call)
    items = [
        HitOut(
            rank=rank,
            score=hit.score,
            id=hit.unit_id,
            document_id=hit.document_id,
            kind=hit.kind,
            text=hit.text,
        )
        for rank, hit in enumerate(found.hits, start=1)
    ]
    cost = total_cost([found.call] if found.call else [])
    return SearchOut(method=body.method, items=items, cost_usd=cost)
