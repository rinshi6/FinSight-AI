"""Answers a question about one page. The model plans, and the engine calculates.

Nothing the model says reaches the user as a figure. A value comes from the engine, and a
number in the model's own words is dropped unless the user or the page said it first.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

from app.calculation import display
from app.calculation.engine import Calculation, calculate, look_up
from app.calculation.program import CalculationError, ErrorCode, Operand, Program, ResultKind, Step
from app.calculation.quantity import CONTEXT, ONE
from app.llm.gateway import Budget, CallRecord, ModelUnavailable, Outcome, Reply
from app.llm.prompts import Prompt, load_prompt
from app.normalization.numbers import SCALES
from app.normalization.pages import EvidenceUnit
from app.verification.checks import HARD, Check, verify
from app.workflow.evidence_text import page_text, user_message

PLAN_PROMPT = "plan_program.v1"
UNVERIFIED = (
    "The arithmetic and the cited numbers are checked. Whether these are the right numbers "
    "for the question has not been verified."
)
ASKED_UNIT = re.compile(r"\bin (?:us )?(?:\$ ?)?(thousand|million|billion)s?\b", re.IGNORECASE)

Operation = Literal[
    "add",
    "subtract",
    "multiply",
    "divide",
    "exp",
    "greater",
    "table_sum",
    "table_average",
    "table_max",
    "table_min",
]


class Model(Protocol):
    """What the workflow needs from the gateway. Tests give a planned reply instead."""

    def ask[T: BaseModel](
        self, prompt: Prompt, user_text: str, reply: type[T], budget: Budget
    ) -> Reply[T]: ...


class PlanOperand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["source", "constant", "step"]
    raw: str
    source_id: str | None


class PlanStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    op: Operation
    args: list[PlanOperand]


class PlanReply(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["calculate", "look_up", "insufficient_evidence"]
    steps: list[PlanStep]
    value: PlanOperand | None
    result_kind: ResultKind
    missing: str | None


@dataclass(frozen=True)
class Answer:
    status: Literal["answered", "abstained"]
    text: str
    calculation: Calculation | None
    reason: Literal["evidence_missing", "calculation_refused", "no_usable_reply"] | None
    limitations: tuple[str, ...]
    calls: tuple[CallRecord, ...]
    checks: tuple[Check, ...] = ()


def answer_question(
    model: Model,
    question: str,
    document_id: str,
    evidence: Iterable[EvidenceUnit],
    budget: Budget,
) -> Answer:
    """The plain pipeline: one plan. The graph in graph.py can also search and plan again."""
    units = list(evidence)
    reply = model.ask(load_prompt(PLAN_PROMPT), user_message(question, units), PlanReply, budget)
    if reply.record.outcome is Outcome.ERROR:
        raise ModelUnavailable(reply.record)
    return carry_out(reply.value, question, {"": document_id}, units, (reply.record,))


def carry_out(
    plan: PlanReply | None,
    question: str,
    documents: Mapping[str, str],
    units: list[EvidenceUnit],
    calls: tuple[CallRecord, ...],
) -> Answer:
    """Calculate what the model planned. "documents" maps "p1" in its citations to a document."""
    if plan is None:
        text = "The model gave no usable reply to this question."
        return Answer("abstained", text, None, "no_usable_reply", (), calls)
    if plan.decision == "insufficient_evidence":
        pages = "page does" if len(documents) == 1 else "pages do"
        text = f"The {pages} not have what this question needs."
        if plan.missing and _says_nothing_new(plan.missing, question, units):
            text = f"{text} Missing: {plan.missing}"
        return Answer("abstained", text, None, "evidence_missing", (), calls)
    try:
        program, result = _run(plan, documents, units)
        result = _in_asked_unit(question, result)
        checks = verify(question, program, result, units)
        if failed := [check for check in checks if check.name in HARD and not check.passed]:
            raise CalculationError(ErrorCode.OPERAND_MISMATCH, failed[0].detail)
    except CalculationError as error:
        text = f"The planned calculation was refused: {error.message.rstrip('.')}."
        return Answer("abstained", text, None, "calculation_refused", (), calls)
    limitations = (*result.limitations, UNVERIFIED)
    return Answer("answered", result.display, result, None, limitations, calls, checks)


def _in_asked_unit(question: str, result: Calculation) -> Calculation:
    """ "In millions" in the question gives a result in millions, if its scale is known."""
    asked = {name.lower() for name in ASKED_UNIT.findall(question)}
    scale = result.unit_multiplier
    if len(asked) != 1 or isinstance(result.value, bool) or scale in (None, ONE):
        return result
    assert scale is not None  # noqa: S101 - for mypy
    wanted = SCALES[asked.pop()]
    value = CONTEXT.multiply(result.value, CONTEXT.divide(scale, wanted))
    text = display.as_text(value, "number", result.currency, wanted)
    return replace(result, value=value, unit_multiplier=wanted, display=text)


def _run(
    plan: PlanReply, documents: Mapping[str, str], units: list[EvidenceUnit]
) -> tuple[Program, Calculation]:
    if plan.decision == "look_up":
        found = look_up(_operand(plan.value, documents) if plan.value else None, units)
        return Program(steps=[], result_kind=found.result_kind), found
    steps = [
        Step(op=step.op, args=[_operand(arg, documents) for arg in step.args[:10]])
        for step in plan.steps[:100]
    ]
    program = Program(steps=steps, result_kind=plan.result_kind)
    result = calculate(program, units)
    if len({each.source_id.partition("/")[0] for each in result.citations}) > 1:
        raise CalculationError(
            ErrorCode.OPERAND_MISMATCH, "the numbers come from different companies"
        )
    return program, result


def _operand(planned: PlanOperand, documents: Mapping[str, str]) -> Operand:
    """The model cites "table_1_c2", or "p2.table_1_c2", and the code adds the document."""
    source_id = None
    if planned.source_id is not None:
        page, _, short = planned.source_id.strip("[]").rpartition(".")
        source_id = f"{documents.get(page, 'unknown')}#{short}"[:200]
    return Operand(kind=planned.kind, raw=planned.raw[:100], source_id=source_id)


def _says_nothing_new(text: str, question: str, units: list[EvidenceUnit]) -> bool:
    """Whether every number in the text was already in the question or on the page."""
    number = re.compile(r"\d+(?:[.,]\d+)*")
    return set(number.findall(text)) <= set(number.findall(f"{question}\n{page_text(units)}"))
