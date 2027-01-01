"""POST /chat: a cited answer or an abstention, and a record of every call (AC-4, AC-8, AC-9)."""

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from app.core.settings import Settings, load_settings
from app.documents.store import save_documents
from app.ingestion.finqa import RawPage
from app.llm.gateway import Budget, BudgetExceeded, CallRecord, Outcome, Reply
from app.llm.prompts import Prompt
from app.main import create_app
from app.normalization.pages import build_page
from app.retrieval.keyword import IndexNotReady, Scope
from app.retrieval.search import Hit, SearchResult
from fastapi import FastAPI
from fastapi.testclient import TestClient
from plans import GROWTH, plan, source
from pydantic import BaseModel, SecretStr
from sqlalchemy import Engine, text

pytestmark = pytest.mark.integration

URL = "/api/v1/chat"
ID = "EXMP/2023/page_10.pdf"
KEY = "sk-this-key-is-invented"
QUESTION = {"question": "How much did revenue grow?", "document_ids": [ID]}


class PlannedModel:
    """Stands in for the gateway: a planned reply, a failure, or a budget that is used up."""

    def __init__(self, reply: dict[str, Any] | None, outcome: Outcome = Outcome.OK) -> None:
        self.reply = reply
        self.outcome = outcome
        self.over_budget = False
        self.budget: Budget | None = None

    def ask[T: BaseModel](
        self, prompt: Prompt, user_text: str, reply: type[T], budget: Budget
    ) -> Reply[T]:
        self.budget = budget
        if self.over_budget:
            raise BudgetExceeded("the call could cost $0.0090, and $0.0050 is left")
        price = Decimal("0.0004321")
        failed = self.outcome is Outcome.ERROR
        record = CallRecord(
            model="planned-model",
            prompt_version=prompt.version,
            outcome=self.outcome,
            attempts=3 if failed else 1,
            from_cache=False,
            input_tokens=1200,
            cached_tokens=100,
            output_tokens=300,
            reasoning_tokens=200,
            cost_usd=price,
            original_cost_usd=price,
            latency_ms=1500,
            original_latency_ms=1500,
            error="timeout" if failed else None,
            response=None if failed else {"output": "zero \x00 and half a pair \ud83d"},
        )
        return Reply(reply.model_validate(self.reply) if self.reply else None, record)


@pytest.fixture(scope="module", autouse=True)
def saved(database: Engine) -> None:
    table = (("in millions", "2023", "2022"), ("revenue", "$ 650", "$ 500"))
    with database.begin() as connection:
        save_documents(connection, [build_page(RawPage(ID, (), (), table, table))])


@pytest.fixture(autouse=True)
def no_records(database: Engine) -> Iterator[None]:
    yield
    with database.begin() as connection:
        connection.execute(text("TRUNCATE query CASCADE"))


@pytest.fixture(scope="module")
def settings(database: Engine) -> Settings:
    changes = {"db_name": database.url.database, "openai_api_key": SecretStr(KEY)}
    return load_settings().model_copy(update=changes)


@pytest.fixture(scope="module")
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


def send(app: FastAPI, model: PlannedModel | None, body: Any = QUESTION) -> Any:
    app.state.model = model
    return TestClient(app, raise_server_exceptions=False).post(URL, json=body)


def rows(database: Engine, table: str) -> list[dict[str, Any]]:
    with database.connect() as connection:
        found = connection.execute(text(f"SELECT * FROM {table}"))  # noqa: S608 - fixed names
        return [dict(row) for row in found.mappings()]


def test_an_answer_comes_with_its_calculation_and_sources(app: FastAPI) -> None:
    response = send(app, PlannedModel(GROWTH))
    assert response.status_code == 200, response.text
    body = response.json()

    assert (body["status"], body["answer"], body["reason"]) == ("answered", "30%", None)
    assert body["calculation"]["value"] == "0.3"
    assert body["calculation"]["formula"] == "(650 - 500) / 500"
    assert [c["source_id"] for c in body["calculation"]["citations"]] == [
        f"{ID}#table_1_c1",
        f"{ID}#table_1_c2",
    ]
    assert "not been verified" in body["limitations"][-1]
    assert [check["name"] for check in body["checks"]] == [
        "sources", "recalculation", "years", "direction", "share", "result_kind",
    ]  # fmt: skip
    assert all(check == check | {"passed": True, "detail": ""} for check in body["checks"])
    assert body["cost_usd"] == "0.0004321"


def test_an_answer_that_does_not_fit_the_question_comes_with_a_warning(app: FastAPI) -> None:
    question = QUESTION | {"question": "How much did revenue grow from 2010 to 2011?"}
    body = send(app, PlannedModel(GROWTH), question).json()

    assert body["status"] == "answered"
    [warning] = [check for check in body["checks"] if not check["passed"]]
    assert warning["name"] == "years"
    assert "2010, 2011" in warning["detail"]


def test_the_question_and_its_call_are_recorded(app: FastAPI, database: Engine) -> None:
    body = send(app, PlannedModel(GROWTH)).json()

    [query] = rows(database, "query")
    assert str(query["id"]) == body["query_id"]
    assert (query["question"], query["document_id"]) == (QUESTION["question"], ID)
    assert (query["run_id"], query["status"]) == (None, "answered")
    assert query["cost_usd"] == Decimal("0.0004321")
    assert query["latency_ms"] >= 0
    assert query["answer"]["calculation"] == body["calculation"]

    [call] = rows(database, "llm_call")
    assert call["query_id"] == query["id"]
    assert (call["model"], call["prompt_version"]) == ("planned-model", "plan_program.v1")
    assert (call["outcome"], call["attempts"], call["from_cache"]) == ("ok", 1, False)
    tokens = ("input_tokens", "cached_tokens", "output_tokens", "reasoning_tokens")
    assert [call[name] for name in tokens] == [1200, 100, 300, 200]
    assert (call["cost_usd"], call["latency_ms"]) == (Decimal("0.0004321"), 1500)


def test_a_reply_with_unusual_characters_is_kept(app: FastAPI, database: Engine) -> None:
    """PostgreSQL's JSONB would refuse both characters, and the record would be lost."""
    assert send(app, PlannedModel(GROWTH)).status_code == 200

    with database.connect() as connection:
        stored = connection.scalar(text("SELECT response::text FROM llm_call"))
    assert "\\u0000" in stored
    assert "\\ud83d" in stored


@pytest.mark.parametrize(
    ("reply", "outcome", "reason"),
    [
        (plan(decision="insufficient_evidence", missing="costs"), Outcome.OK, "evidence_missing"),
        (
            plan(decision="look_up", value=source("table_1_c1", "651")),
            Outcome.OK,
            "calculation_refused",
        ),
        (None, Outcome.REFUSED, "no_usable_reply"),
    ],
)
def test_an_abstention_has_a_reason_and_no_value(
    app: FastAPI,
    database: Engine,
    reply: dict[str, Any] | None,
    outcome: Outcome,
    reason: str,
) -> None:
    response = send(app, PlannedModel(reply, outcome))
    body = response.json()

    assert response.status_code == 200, response.text
    assert (body["status"], body["reason"], body["calculation"]) == ("abstained", reason, None)
    assert body["cost_usd"] == ("0.0008642" if reason == "calculation_refused" else "0.0004321")
    assert [row["status"] for row in rows(database, "query")] == ["abstained"]
    calls = 2 if reason == "calculation_refused" else 1  # a refused plan is planned again
    assert [row["outcome"] for row in rows(database, "llm_call")] == [outcome.value] * calls


def test_a_model_that_cannot_be_reached(app: FastAPI, database: Engine) -> None:
    response = send(app, PlannedModel(None, Outcome.ERROR))

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "model_unavailable"
    [query] = rows(database, "query")
    assert (query["status"], query["cost_usd"]) == ("failed", Decimal("0.0004321"))
    [call] = rows(database, "llm_call")
    assert (call["outcome"], call["attempts"], call["error"]) == ("error", 3, "timeout")


def test_a_question_that_would_cost_too_much(
    app: FastAPI, settings: Settings, database: Engine
) -> None:
    model = PlannedModel(GROWTH)
    model.over_budget = True
    response = send(app, model)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "budget_exceeded"
    assert model.budget is not None
    assert model.budget.limit == settings.question_budget_usd
    assert [(q["status"], q["cost_usd"]) for q in rows(database, "query")] == [("failed", 0)]
    assert rows(database, "llm_call") == []


def test_without_a_key_only_questions_fail(settings: Settings) -> None:
    app = create_app(settings.model_copy(update={"openai_api_key": None}))
    client = TestClient(app, raise_server_exceptions=False)

    response = client.post(URL, json=QUESTION)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "model_not_configured"
    assert client.get("/api/v1/documents").status_code == 200


def test_an_unknown_document_costs_nothing(app: FastAPI) -> None:
    model = PlannedModel(GROWTH)
    response = send(app, model, {**QUESTION, "document_ids": ["EXMP/2023/page_11.pdf"]})

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "document_not_found"
    assert model.budget is None


@pytest.mark.parametrize(
    "change",
    [
        {"question": "   "},
        {"question": "x" * 1001},
        {"question": "zero \x00"},
        {"document_ids": [ID, ID]},
        {"document_ids": ["zero \x00"]},
        {"ticker": "EXMP"},  # limits a search, but the document is named
        {"fiscal_year": 2023},
        {"document_ids": [], "ticker": "zero \x00"},
        {"model": "a-more-expensive-one"},
    ],
)
def test_a_bad_request_never_reaches_the_model(app: FastAPI, change: dict[str, Any]) -> None:
    model = PlannedModel(GROWTH)
    response = send(app, model, {**QUESTION, **change})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert model.budget is None


def test_the_key_is_nowhere_in_the_records(app: FastAPI, database: Engine) -> None:
    assert KEY not in send(app, PlannedModel(GROWTH)).text
    assert KEY not in str(rows(database, "query") + rows(database, "llm_call"))


OLDER, OTHER = "EXMP/2021/page_4.pdf", "OTHR/2023/page_5.pdf"


class PlannedSearcher:
    """Finds the planned units in the scope, or fails."""

    def __init__(self, *found: str) -> None:
        self.found = found
        self.problem: Exception | None = None
        self.scopes: list[Scope] = []

    def search(
        self, question: str, method: str, scope: Scope, limit: int, budget: Budget
    ) -> SearchResult:
        self.scopes.append(scope)
        if self.problem:
            raise self.problem
        hits = tuple(Hit(f"{each}#table_1", each, "table_row", "", 1.0) for each in self.found)
        price = Decimal("0.0000004")
        call = CallRecord("e", "embedding", Outcome.OK, 1, False, 20, 0, 0, 0, price, price, 9, 9)
        return SearchResult(hits, call)


@pytest.fixture
def searcher(app: FastAPI, database: Engine) -> Iterator[PlannedSearcher]:
    table = (("in millions", "2023", "2022"), ("revenue", "$ 650", "$ 500"))
    with database.begin() as connection:
        save_documents(
            connection,
            [build_page(RawPage(each, (), (), table, table)) for each in (ID, OLDER, OTHER)],
        )
    before, app.state.searcher = app.state.searcher, PlannedSearcher(OTHER, ID, OTHER, OLDER)
    yield app.state.searcher
    app.state.searcher = before


def test_without_a_document_the_best_pages_are_read(
    app: FastAPI, searcher: PlannedSearcher, database: Engine
) -> None:
    model = PlannedModel(plan(decision="look_up", value=source("p2.table_1_c1", "650")))
    body = {"question": "What was revenue?", "ticker": "EXMP", "fiscal_year": 2023}
    response = send(app, model, body)

    assert response.status_code == 200, response.text
    answer = response.json()
    assert answer["documents_read"] == [OTHER, ID, OLDER]  # the best first, each of them once
    assert [each["source_id"] for each in answer["calculation"]["citations"]] == [
        f"{ID}#table_1_c1"
    ]
    assert searcher.scopes == [Scope(None, "EXMP", 2023)]
    [query] = rows(database, "query")
    assert query["document_id"] is None
    assert query["cost_usd"] == Decimal("0.0004325")  # the search and the plan
    assert {row["prompt_version"] for row in rows(database, "llm_call")} == {
        "embedding",
        "plan_from_pages.v1",
    }


def test_nothing_found_is_an_abstention(app: FastAPI, searcher: PlannedSearcher) -> None:
    searcher.found = ()
    response = send(app, PlannedModel(GROWTH), {"question": "What was revenue?"})

    assert response.status_code == 200
    assert (response.json()["status"], response.json()["reason"]) == (
        "abstained",
        "evidence_missing",
    )


def test_a_search_that_is_not_ready(
    app: FastAPI, searcher: PlannedSearcher, database: Engine
) -> None:
    searcher.problem = IndexNotReady()
    response = send(app, PlannedModel(GROWTH), {"question": "What was revenue?"})

    assert (response.status_code, response.json()["error"]["code"]) == (503, "index_not_ready")
    assert [row["status"] for row in rows(database, "query")] == ["failed"]


def test_a_search_is_recorded_when_the_model_fails(
    app: FastAPI, searcher: PlannedSearcher, database: Engine
) -> None:
    response = send(app, PlannedModel(None, Outcome.ERROR), {"question": "What was revenue?"})

    assert (response.status_code, response.json()["error"]["code"]) == (503, "model_unavailable")
    assert len(rows(database, "llm_call")) == 2


def test_two_plans_are_both_recorded(app: FastAPI, database: Engine) -> None:
    refused = plan(decision="look_up", value=source("table_1_c1", "999"))
    response = send(app, PlannedModel(refused))

    assert response.json()["reason"] == "calculation_refused"
    assert [row["prompt_version"] for row in rows(database, "llm_call")] == [
        "plan_program.v1",
        "plan_program.v1+replan.v1",
    ]
    assert response.json()["cost_usd"] == "0.0008642"
