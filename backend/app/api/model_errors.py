"""What a caller learns when a model could not help."""

from app.core.errors import ApiError
from app.llm.gateway import BudgetExceeded, ModelUnavailable


def not_configured(what: str) -> ApiError:
    message = f"{what} an OpenAI key. Set OPENAI_API_KEY in .env and start again."
    return ApiError(503, "model_not_configured", message)


def no_answer(error: BudgetExceeded | ModelUnavailable) -> ApiError:
    if isinstance(error, BudgetExceeded):
        message = "This question could cost more than its limit, so it was not asked."
        return ApiError(503, "budget_exceeded", message)
    message = "The language model did not answer. Try again later."
    return ApiError(503, "model_unavailable", message)
