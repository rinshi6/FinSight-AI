"""What a caller learns when a model or the search could not help."""

from app.core.errors import ApiError
from app.llm.gateway import BudgetExceeded, ModelUnavailable
from app.retrieval.keyword import IndexNotReady
from app.retrieval.rerank import RerankerNotReady


def not_configured(what: str) -> ApiError:
    message = f"{what} an OpenAI key. Set OPENAI_API_KEY in .env and start again."
    return ApiError(503, "model_not_configured", message)


def no_answer(error: BudgetExceeded | ModelUnavailable) -> ApiError:
    if isinstance(error, BudgetExceeded):
        message = "This question could cost more than its limit, so it was not asked."
        return ApiError(503, "budget_exceeded", message)
    message = "The language model did not answer. Try again later."
    return ApiError(503, "model_unavailable", message)


def search_problem(error: IndexNotReady | RerankerNotReady) -> ApiError:
    if isinstance(error, RerankerNotReady):
        message = "The reranking model is not usable. Run scripts/download_reranker.py."
        return ApiError(503, "reranker_not_ready", message)
    message = "The search index is not complete. Run scripts/database.py load and embed.py."
    return ApiError(503, "index_not_ready", message)
