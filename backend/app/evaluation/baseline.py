"""Experiment 1, the baseline: the model sees the page and calculates by itself.

This breaks rule 1 on purpose, to measure what the calculation engine is worth. Its values
are only scored and never shown to a user.
"""

from collections.abc import Iterable
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.llm.gateway import Budget, Reply
from app.llm.prompts import load_prompt
from app.normalization.pages import EvidenceUnit
from app.workflow.answer import Model
from app.workflow.evidence_text import user_message

BASELINE_PROMPT = "baseline_answer.v1"


class DirectReply(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    kind: Literal["number", "percent", "yes_no", "insufficient_evidence"]
    number: float | None
    yes: bool | None
    sources: list[str]


def ask_directly(
    model: Model, question: str, evidence: Iterable[EvidenceUnit], budget: Budget
) -> Reply[DirectReply]:
    prompt = load_prompt(BASELINE_PROMPT)
    return model.ask(prompt, user_message(question, evidence), DirectReply, budget)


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
