"""Experiments 1 to 3: the model sees the page, or three pages, and calculates by itself.

This breaks rule 1 on purpose, to measure what the calculation engine is worth. Its values
are only scored and never shown to a user.
"""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.llm.gateway import Budget, Reply
from app.llm.prompts import Prompt, load_prompt
from app.workflow.answer import Model
from app.workflow.evidence_text import in_blocks, pages_text, user_message
from app.workflow.graph import Found

BASELINE_PROMPT = "baseline_answer.v1"
BASELINE_PAGES_PROMPT = "baseline_pages.v1"


class DirectReply(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    kind: Literal["number", "percent", "yes_no", "insufficient_evidence"]
    number: float | None
    yes: bool | None
    sources: list[str]


def direct_request(question: str, found: Found) -> tuple[Prompt, str]:
    if found.searched:
        return load_prompt(BASELINE_PAGES_PROMPT), in_blocks(question, pages_text(found.pages))
    [page] = found.pages.values()
    return load_prompt(BASELINE_PROMPT), user_message(question, page)


def ask_directly(model: Model, question: str, found: Found, budget: Budget) -> Reply[DirectReply]:
    return model.ask(*direct_request(question, found), DirectReply, budget)


def value_of(reply: DirectReply | None) -> Decimal | bool | None:
    """The answer in our convention, where a percentage is a fraction. None is no answer."""
    if reply is None:
        return None
    if reply.kind == "yes_no":
        return reply.yes
    if reply.number is None or reply.kind == "insufficient_evidence":
        return None
    number = Decimal(str(reply.number))
    return number / 100 if reply.kind == "percent" else number
