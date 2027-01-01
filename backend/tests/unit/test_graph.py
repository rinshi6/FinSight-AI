"""The graph: at most two plans, never a lost result, and no calculation across companies."""

from decimal import Decimal
from typing import Any

import pytest
from app.ingestion.finqa import RawPage
from app.llm.gateway import Budget, BudgetExceeded, CallRecord, ModelUnavailable, Outcome, Reply
from app.llm.prompts import Prompt
from app.normalization.pages import build_page
from app.workflow.evidence_text import user_message
from app.workflow.graph import REPLAN_WITHIN_SECONDS, Found, Tools, run_graph
from langsmith.utils import get_env_var, tracing_is_enabled
from plans import DOC, EVIDENCE, GROWTH, plan, record, source
from pydantic import BaseModel

QUESTION = "How much did revenue grow?"
REFUSED = plan(decision="look_up", value=source("table_1_c1", "999"))  # not what the cell says
TABLE = (("in millions", "2022", "2021"), ("revenue", "$ 90", "$ 80"))


def evidence(document_id: str) -> Any:
    return build_page(RawPage(document_id, (), (), TABLE, TABLE)).evidence


class PlannedModel:
    """Gives the planned replies one after another. An exception is raised."""

    def __init__(self, *replies: dict[str, Any] | Outcome | Exception) -> None:
        self.replies = list(replies)
        self.sent: list[tuple[Prompt, str]] = []

    def ask[T: BaseModel](
        self, prompt: Prompt, user_text: str, reply: type[T], budget: Budget
    ) -> Reply[T]:
        self.sent.append((prompt, user_text))
        planned = self.replies.pop(0)
        if isinstance(planned, Exception):
            raise planned
        if isinstance(planned, Outcome):
            return Reply(None, record(planned))
        return Reply(reply.model_validate(planned), record())


def run(model: PlannedModel, found: Found | None = None, seconds: float = 0) -> Any:
    times = iter([0.0, seconds, seconds])
    one_page = Found({DOC: EVIDENCE})
    tools = Tools(model, lambda: found or one_page, Budget(Decimal(1)), lambda: next(times))
    return run_graph(QUESTION, tools)


def test_a_good_plan_is_one_call() -> None:
    model = PlannedModel(GROWTH)

    assert run(model).text == "30%"
    [(prompt, message)] = model.sent
    assert (prompt.version, message) == ("plan_program.v1", user_message(QUESTION, EVIDENCE))


def test_a_refused_plan_is_corrected_with_the_reason() -> None:
    model = PlannedModel(REFUSED, GROWTH)
    answer = run(model)

    assert (answer.status, answer.text, len(answer.calls)) == ("answered", "30%", 2)
    (first, _), (second, message) = model.sent
    assert second.version == "plan_program.v1+replan.v1"
    assert second.text.startswith(first.text)
    assert "<refused_plan>" in message
    assert "999" in message.partition("<refused_plan>")[2]
    assert "was refused" in message


def test_a_system_with_one_plan_never_asks_twice() -> None:
    model = PlannedModel(REFUSED, GROWTH)
    tools = Tools(model, lambda: Found({DOC: EVIDENCE}), Budget(Decimal(1)), most_plans=1)
    answer = run_graph(QUESTION, tools)

    assert (answer.reason, len(model.sent)) == ("calculation_refused", 1)


def test_an_answer_keeps_its_program() -> None:
    answer = run(PlannedModel(GROWTH))

    assert [step.op for step in answer.program.steps] == ["subtract", "divide"]
    assert run(PlannedModel(REFUSED, REFUSED)).program is None


def test_there_is_never_a_third_plan() -> None:
    model = PlannedModel(REFUSED, REFUSED, GROWTH)
    answer = run(model)

    assert (answer.status, answer.reason) == ("abstained", "calculation_refused")
    assert len(model.sent) == len(answer.calls) == 2


@pytest.mark.parametrize("first", [plan(decision="insufficient_evidence"), Outcome.REFUSED])
def test_only_a_refused_calculation_is_planned_again(first: Any) -> None:
    model = PlannedModel(first)
    assert run(model).status == "abstained"
    assert len(model.sent) == 1


def test_no_second_plan_after_the_time_limit() -> None:
    late = PlannedModel(REFUSED)
    assert run(late, seconds=REPLAN_WITHIN_SECONDS).reason == "calculation_refused"
    assert len(late.sent) == 1
    assert run(PlannedModel(REFUSED, GROWTH), seconds=REPLAN_WITHIN_SECONDS - 1).text == "30%"


@pytest.mark.parametrize(
    ("second", "calls"),
    [(BudgetExceeded("too much"), 1), (Outcome.ERROR, 2), (Outcome.REFUSED, 2)],
)
def test_the_first_result_stands_if_the_second_plan_fails(second: Any, calls: int) -> None:
    answer = run(PlannedModel(REFUSED, second))

    assert (answer.status, answer.reason) == ("abstained", "calculation_refused")
    assert "does not have this number" in answer.text
    assert len(answer.calls) == calls  # a failed call is recorded too


def test_without_a_first_plan_there_is_an_error() -> None:
    with pytest.raises(BudgetExceeded):
        run(PlannedModel(BudgetExceeded("too much")))
    with pytest.raises(ModelUnavailable):
        run(PlannedModel(Outcome.ERROR))


ACME, ACME_TOO, OTHER = "ACME/2022/page_1.pdf", "ACME/2021/page_2.pdf", "OTHR/2022/page_3.pdf"
SEARCH_CALL: CallRecord = record()


def searched(*documents: str) -> Found:
    return Found({each: evidence(each) for each in documents}, True, (SEARCH_CALL,))


def test_a_citation_names_the_page_it_came_from() -> None:
    model = PlannedModel(plan(decision="look_up", value=source("p2.table_1_c1", "90")))
    answer = run(model, searched(OTHER, ACME))

    assert answer.calculation.citations[0].source_id == f"{ACME}#table_1_c1"
    assert len(answer.calls) == 2  # the search and the plan
    [(prompt, message)] = model.sent
    assert prompt.version == "plan_from_pages.v1"
    assert f"[p2] {ACME}\n[p2.table_0] in millions | c1: 2022 | c2: 2021" in message


@pytest.mark.parametrize("cited", ["table_1_c1", "p3.table_1_c1", "p1.p2.table_1_c1"])
def test_a_page_that_was_not_read_cannot_be_cited(cited: str) -> None:
    wrong = plan(decision="look_up", value=source(cited, "90"))
    assert run(PlannedModel(wrong, wrong), searched(ACME, OTHER)).reason == "calculation_refused"


def total(*cells: str) -> dict[str, Any]:
    return plan(steps=[{"op": "add", "args": [source(cell, "90") for cell in cells]}])


def test_two_companies_are_never_mixed() -> None:
    mixed = total("p1.table_1_c1", "p2.table_1_c1")
    answer = run(PlannedModel(mixed, mixed), searched(ACME, OTHER))
    assert (answer.status, answer.calculation) == ("abstained", None)
    assert "different companies" in answer.text
    assert run(PlannedModel(mixed), searched(ACME, ACME_TOO)).status == "answered"


def test_nothing_found_costs_no_plan() -> None:
    model = PlannedModel()
    answer = run(model, Found({}, True, (SEARCH_CALL,)))
    assert (answer.status, answer.reason, model.sent) == ("abstained", "evidence_missing", [])
    assert answer.calls == (SEARCH_CALL,)


def test_nothing_is_sent_to_langsmith(monkeypatch: pytest.MonkeyPatch) -> None:
    """Even if a variable on the computer turns its tracing on for another project."""
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "invented")
    get_env_var.cache_clear()  # type: ignore[attr-defined]
    seen = []

    def find() -> Found:
        seen.append(tracing_is_enabled())
        return Found({DOC: EVIDENCE})

    assert tracing_is_enabled()
    run_graph(QUESTION, Tools(PlannedModel(GROWTH), find, Budget(Decimal(1))))
    get_env_var.cache_clear()  # type: ignore[attr-defined]
    assert seen == [False]
