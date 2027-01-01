"""Experiment 1: one prediction per question, honest totals, and a price before the start."""

from collections.abc import Mapping
from decimal import Decimal
from typing import Any

import pytest
from app.calculation.engine import calculate
from app.calculation.program import Operand, Program, Step
from app.evaluation.baseline import DirectReply, value_of
from app.evaluation.experiment import (
    ApprovalNeeded,
    Outcomes,
    Prediction,
    against,
    baseline,
    check_price,
    percentile,
    run_questions,
    summarise,
    without,
    workflow,
)
from app.evaluation.labels import Label
from app.evaluation.metrics import Category
from app.ingestion.finqa import Question, RawPage
from app.llm.gateway import Budget, CallRecord, ModelUnavailable, Outcome, Reply
from app.llm.prompts import Prompt
from app.normalization.pages import build_page
from app.verification.checks import Check
from app.workflow.answer import Answer
from app.workflow.graph import Found
from plans import EVIDENCE
from pydantic import BaseModel, ValidationError

DOC = "EXMP/2023/page_10.pdf"
PAGES = {DOC: build_page(RawPage(DOC, ("revenue was 650 .",), (), (("",),), (("",),)))}


def reply(**changes: Any) -> DirectReply:
    empty: dict[str, Any] = {"kind": "number", "number": None, "yes": None, "sources": []}
    return DirectReply.model_validate({**empty, **changes})


@pytest.mark.parametrize(
    ("given", "value"),
    [
        (reply(number=650.5), Decimal("650.5")),
        (reply(kind="percent", number=23.58), Decimal("0.2358")),
        (reply(kind="yes_no", yes=False), False),
        (reply(kind="insufficient_evidence", number=5), None),
        (reply(kind="number"), None),
        (reply(kind="yes_no", number=1), None),
        (None, None),
    ],
)
def test_a_reply_becomes_one_value(given: DirectReply | None, value: Decimal | bool | None) -> None:
    found = value_of(given)
    assert (found, type(found)) == (value, type(value))


@pytest.mark.parametrize("text", ["NaN", "Infinity", "1e999"])
def test_a_reply_without_a_real_number_is_refused(text: str) -> None:
    with pytest.raises(ValidationError):
        DirectReply.model_validate_json(
            f'{{"kind": "number", "number": {text}, "yes": null, "sources": []}}'
        )


class ScriptedModel:
    """Answers each question as the test says. The words of the question pick the reply."""

    def __init__(self, replies: Mapping[str, dict[str, Any] | Outcome]) -> None:
        self.replies = replies

    def ask[T: BaseModel](
        self, prompt: Prompt, user_text: str, reply: type[T], budget: Budget
    ) -> Reply[T]:
        budget.reserve(Decimal("0.001"))
        planned = next(value for words, value in self.replies.items() if words in user_text)
        outcome = planned if isinstance(planned, Outcome) else Outcome.OK
        empty: dict[str, Any] = {"kind": "number", "number": None, "yes": None, "sources": []}
        value = None if isinstance(planned, Outcome) else reply.model_validate({**empty, **planned})
        price = Decimal("0.001")
        record = CallRecord(
            "m",
            prompt.version,
            outcome,
            1,
            False,
            1000,
            0,
            200,
            50,
            price,
            price,
            900,
            900,
            response={"model": "m-2026"},
        )
        return Reply(value, record)


REPLIES: dict[str, dict[str, Any] | Outcome] = {
    "first": {"number": 650},
    "second": {"kind": "percent", "number": 30},
    "third": {"number": -5},
    "fourth": Outcome.ERROR,
    "fifth": {"kind": "insufficient_evidence"},
}
QUESTIONS = [Question(f"dev:{word}", "dev", DOC, f"the {word} one") for word in REPLIES]
LABELS = {
    "dev:first": Label("dev:first", "add(1, 2)", 650.0, {"text_0": ""}, ""),
    "dev:second": Label("dev:second", "add(1, 2), divide(#0, 2)", 30.0, {"table_1": ""}, ""),
    "dev:third": Label("dev:third", "add(1, 2)", 5.0, {"table_1": "", "text_0": ""}, ""),
    "dev:fourth": Label("dev:fourth", "add(1, 2)", 1.0, {"text_0": ""}, ""),
    "dev:fifth": Label("dev:fifth", "add(1, 2)", 1.0, {"text_0": ""}, ""),
}


def run(limit: str = "1", question_limit: str = "1") -> list[Prediction]:
    budget = Budget(Decimal(limit))
    model = ScriptedModel(REPLIES)
    system = baseline(model, lambda _: Found({DOC: PAGES[DOC].evidence}))
    return run_questions(system, QUESTIONS, budget, Decimal(question_limit))


def test_every_question_gets_one_prediction_in_order_also_a_failed_one() -> None:
    predictions = run()

    assert [each.question.key for each in predictions] == [q.key for q in QUESTIONS]
    assert [each.value for each in predictions] == [
        Decimal(650),
        Decimal("0.3"),
        Decimal(-5),
        None,
        None,
    ]


def test_the_model_alone_can_also_read_several_pages() -> None:
    sent: list[tuple[str, str]] = []

    class Listening(ScriptedModel):
        def ask[T: BaseModel](
            self, prompt: Prompt, user_text: str, reply: type[T], budget: Budget
        ) -> Reply[T]:
            sent.append((prompt.version, user_text))
            return super().ask(prompt, user_text, reply, budget)

    page, search = PAGES[DOC].evidence, run()[0].calls[0]
    found = Found({DOC: page, "OTHR/2023/page_1.pdf": page}, searched=True, calls=(search,))
    system = baseline(Listening(REPLIES), lambda _: found)
    [first] = run_questions(system, QUESTIONS[:1], Budget(Decimal(1)), Decimal(1))

    [(prompt, message)] = sent
    assert prompt == "baseline_pages.v1"
    assert "[p2] OTHR/2023/page_1.pdf" in message
    assert first.value == Decimal(650)
    assert len(first.calls) == 2 and first.calls[0] is search


def test_a_question_that_cannot_be_paid_still_counts() -> None:
    predictions = run(question_limit="0")

    assert len(predictions) == len(QUESTIONS)
    assert {(each.value, each.calls) for each in predictions} == {(None, ())}


def test_all_questions_together_stay_within_the_limit_of_the_run() -> None:
    predictions = run(limit="0.002")

    assert len(predictions) == len(QUESTIONS)
    assert sum(bool(each.calls) for each in predictions) == 2


def test_the_summary_divides_by_all_questions() -> None:
    summary, categories = summarise(run(), LABELS)

    assert categories == {
        "dev:first": Category.CORRECT,
        "dev:second": Category.SCALE,
        "dev:third": Category.SIGN,
        "dev:fourth": Category.NO_ANSWER,
        "dev:fifth": Category.NO_ANSWER,
    }
    assert summary["answer_match"]["correct"] == 1
    assert summary["answer_match"]["questions"] == 5
    assert summary["answer_match"]["share"] == 0.2
    assert summary["categories"]["no answer"] == 2
    assert summary["by_steps"] == {
        "1": {"correct": 1, "questions": 4},
        "2": {"correct": 0, "questions": 1},
    }
    assert summary["by_evidence"]["both"] == {"correct": 0, "questions": 1}
    assert summary["calls"]["outcomes"] == {"error": 1, "ok": 4}
    assert summary["calls"]["cost_usd"] == "0.005"
    assert summary["calls"]["input_tokens"] == 5000
    assert summary["calls"]["reported_models"] == ["m-2026"]


def test_a_question_without_a_call_is_visible_in_the_summary() -> None:
    summary, _ = summarise(run(question_limit="0"), LABELS)

    assert summary["calls"]["not_made"] == 5
    assert summary["answer_match"]["correct"] == 0


def test_percentile_is_a_measured_value() -> None:
    assert percentile(list(range(1, 101)), 95) == 95
    assert percentile([7], 95) == 7
    assert percentile([3, 1, 2], 50) == 2


@pytest.mark.parametrize(
    ("estimate", "approved", "limit"),
    [("0.25", None, "0.25"), ("0.10", None, "0.25"), ("0.30", "0.40", "0.40")],
)
def test_a_run_within_the_limit_may_start(estimate: str, approved: str | None, limit: str) -> None:
    amount = Decimal(approved) if approved else None
    assert check_price(Decimal(estimate), amount) == Decimal(limit)


@pytest.mark.parametrize(("estimate", "approved"), [("0.2501", None), ("0.50", "0.40")])
def test_an_expensive_run_needs_approval(estimate: str, approved: str | None) -> None:
    with pytest.raises(ApprovalNeeded, match=r"\$0\."):
        check_price(Decimal(estimate), Decimal(approved) if approved else None)


def test_a_workflow_keeps_its_reason_and_a_failed_call_counts() -> None:
    call = run()[0].calls[0]

    def answer(question: Question, budget: Budget) -> Answer:
        if "first" in question.question:
            raise ModelUnavailable(call)
        return Answer("abstained", "no", None, "calculation_refused", (), (call, call))

    first, second = run_questions(workflow(answer), QUESTIONS[:2], Budget(Decimal(1)), Decimal(1))
    assert (first.value, first.calls) == (None, (call,))
    assert (second.value, second.calls, second.reason) == (
        None,
        (call, call),
        "calculation_refused",
    )


def test_warnings_are_counted_for_right_and_wrong_answers() -> None:
    def system(question: Question, budget: Budget) -> Outcomes:
        value = {"dev:first": Decimal(650), "dev:second": Decimal(7)}.get(question.key)
        return Outcomes(value, (), (), warnings=("years",) if value else ())

    predictions = run_questions(system, QUESTIONS, Budget(Decimal(1)), Decimal(1))
    summary, _ = summarise(predictions, LABELS)

    assert predictions[0].warnings == ("years",)
    assert summary["with_a_warning"] == {"correct": 1, "wrong": 1}


def test_the_failed_checks_of_an_answer_become_its_warnings() -> None:
    cells = [("table_1_c1", "650"), ("table_1_c2", "500")]
    args = [Operand(kind="source", source_id=f"{DOC}#{cell}", raw=raw) for cell, raw in cells]
    result = calculate(Program(steps=[Step(op="add", args=args)], result_kind="number"), EVIDENCE)
    checks = (Check("sources", True), Check("years", False, "why"))
    given = Answer("answered", "1,150", result, None, (), (), checks)

    [found] = run_questions(
        workflow(lambda *_: given), QUESTIONS[:1], Budget(Decimal(1)), Decimal(1)
    )
    assert (found.value, found.warnings) == (Decimal(1150), ("years",))


def test_the_labelled_evidence_is_taken_off_the_page_and_nothing_else() -> None:
    kept = without(EVIDENCE, {"table_1": "", "text_2": ""})

    assert [unit.id.partition("#")[2] for unit in kept] == ["text_0", "table_0", "table_2"]


def test_two_systems_are_compared_question_by_question() -> None:
    before = {"a": "correct", "b": "wrong", "c": "no answer", "d": "correct", "e": "sign"}
    now = {
        "a": Category.CORRECT,
        "b": Category.CORRECT,
        "c": Category.CORRECT,
        "d": Category.SIGN,
        "e": Category.WRONG,
    }
    result = against(before, now)
    assert (result["newly_correct"], result["newly_wrong"], result["mean"]) == (2, 1, 0.2)
    with pytest.raises(ValueError, match="same questions"):
        against({"a": "correct"}, now)
