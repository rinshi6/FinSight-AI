"""POST /search: ranked evidence by words and by meaning, with filters and clear errors."""

from collections.abc import Sequence
from decimal import Decimal
from typing import Any

import pytest
from app.core.settings import Settings, load_settings
from app.documents.store import save_documents
from app.ingestion.finqa import RawPage
from app.llm.gateway import Budget, BudgetExceeded, CallRecord, Embedded, Outcome
from app.main import create_app
from app.normalization.pages import Page, build_page
from app.retrieval.index import build
from app.retrieval.keyword import Scope
from app.retrieval.rerank import RerankerNotReady
from app.retrieval.search import Searcher
from app.retrieval.semantic import nearest_query
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

pytestmark = pytest.mark.integration

URL = "/api/v1/search"
ONE = "ACME/2020/page_1.pdf"
TWO = "ACME/2021/page_2.pdf"
THREE = "OTHR/2021/page_3.pdf"
MEANINGS = {"revenue": 0, "sales": 0, "turnover": 0, "staff": 1}  # words with one direction


def page(document_id: str, *sentences: str) -> Page:
    table = (("in millions", "2020"), ("revenue", "$ 650"))
    return build_page(RawPage(document_id, sentences, (), table, table))


PAGES = [
    page(ONE, "sales grew .", "staff left ."),
    page(TWO, "sales grew .", "the weather was fine ."),
    page(THREE, "turnover grew ."),
]


class PlannedEmbedder:
    """Puts texts with words of one meaning in one direction."""

    embedding_model = "planned"

    def __init__(self) -> None:
        self.outcome = Outcome.OK
        self.over_budget = False
        self.asked: list[str] = []

    def embed(self, texts: Sequence[str], budget: Budget, *, keep: bool = True) -> Embedded:
        if self.over_budget:
            raise BudgetExceeded("too much")
        self.asked += texts
        price = Decimal("0.0000004")
        record = CallRecord(
            "planned", "embedding", self.outcome, 1, False, 20, 0, 0, 0, price, price, 9, 9
        )
        vectors = [self.vector(each) for each in texts]
        return Embedded(vectors if self.outcome is Outcome.OK else None, record)

    def vector(self, words: str) -> list[float]:
        vector = [0.0] * 1536
        vector[9] = 0.1
        for word, place in MEANINGS.items():
            vector[place] += float(word in words)
        return vector


class PlannedReranker:
    """Likes long texts, or cannot be used."""

    def __init__(self) -> None:
        self.ready = True
        self.read: list[str] = []

    def scores(self, question: str, texts: Sequence[str]) -> list[float]:
        if not self.ready:
            raise RerankerNotReady("model.onnx is missing")
        self.read += texts
        return [float(len(each)) for each in texts]


@pytest.fixture(scope="module", autouse=True)
def saved(database: Engine) -> None:
    with database.begin() as connection:
        save_documents(connection, PAGES)
    build(database, PlannedEmbedder(), Budget(Decimal(1)))


@pytest.fixture(scope="module")
def settings(database: Engine) -> Settings:
    return load_settings().model_copy(update={"db_name": database.url.database})


@pytest.fixture
def embedder() -> PlannedEmbedder:
    return PlannedEmbedder()


@pytest.fixture
def reranker() -> PlannedReranker:
    return PlannedReranker()


@pytest.fixture
def app(settings: Settings, embedder: PlannedEmbedder, reranker: PlannedReranker) -> FastAPI:
    app = create_app(settings)
    limit = settings.question_budget_usd
    app.state.searcher = Searcher(app.state.engine, embedder, limit, reranker)
    return app


def search(app: FastAPI, asked: str, **changes: Any) -> Any:
    client = TestClient(app, raise_server_exceptions=False)
    return client.post(URL, json={"question": asked, "method": "keyword", **changes})


def ids(response: Any) -> list[str]:
    assert response.status_code == 200, response.text
    return [item["id"] for item in response.json()["items"]]


def test_keyword_search_finds_shared_words_only(app: FastAPI) -> None:
    response = search(app, "How did the staff change?")

    assert ids(response) == [f"{ONE}#text_1"]
    [item] = response.json()["items"]
    assert (item["rank"], item["document_id"], item["kind"]) == (1, ONE, "text")
    assert item["text"] == "staff left ."
    assert item["score"] > 0
    assert response.json()["cost_usd"] == "0"


def test_a_row_is_found_by_its_header_and_shown_as_printed(app: FastAPI) -> None:
    response = search(app, "millions 2020 revenue", document_id=ONE, limit=1)

    assert ids(response) == [f"{ONE}#table_1"]
    assert response.json()["items"][0]["text"] == "revenue | $ 650"


def test_semantic_search_finds_other_words_with_the_same_meaning(app: FastAPI) -> None:
    response = search(app, "turnover", method="semantic", document_id=ONE, limit=2)

    assert set(ids(response)) == {f"{ONE}#text_0", f"{ONE}#table_1"}
    assert response.json()["cost_usd"] == "0.0000004"
    assert ids(search(app, "turnover", document_id=ONE)) == []


@pytest.mark.parametrize("method", ["keyword", "semantic", "hybrid", "reranked"])
@pytest.mark.parametrize(
    ("scope", "documents"),
    [
        ({}, {ONE, TWO, THREE}),
        ({"document_id": TWO}, {TWO}),
        ({"ticker": "ACME"}, {ONE, TWO}),
        ({"fiscal_year": 2021}, {TWO, THREE}),
        ({"ticker": "ACME", "fiscal_year": 2021}, {TWO}),
        ({"ticker": "NONE"}, set()),
    ],
)
def test_filters(app: FastAPI, method: str, scope: dict[str, Any], documents: set[str]) -> None:
    items = search(app, "revenue", method=method, limit=20, **scope).json()["items"]

    assert {item["document_id"] for item in items} == documents
    assert [item["rank"] for item in items] == list(range(1, len(items) + 1))


@pytest.mark.parametrize("method", ["keyword", "semantic"])
def test_equal_scores_are_ordered_by_document_and_position(app: FastAPI, method: str) -> None:
    found = [ids(search(app, "sales", method=method, limit=2)) for _ in range(3)]
    if method == "keyword":
        assert found == [[f"{ONE}#text_0", f"{TWO}#text_0"]] * 3
    else:
        assert found[0] == found[1] == found[2]
        items = search(app, "sales", method=method, limit=20).json()["items"]
        same = [item["id"] for item in items if item["score"] == items[0]["score"]]
        assert same == [
            f"{ONE}#text_0",
            f"{ONE}#table_1",
            f"{TWO}#text_0",
            f"{TWO}#table_1",
            f"{THREE}#text_0",
            f"{THREE}#table_1",
        ]


def test_hybrid_adds_the_votes_of_both_rankings(app: FastAPI, embedder: PlannedEmbedder) -> None:
    items = search(app, "sales staff", method="hybrid", document_id=ONE).json()["items"]
    words = ids(search(app, "sales staff", document_id=ONE))
    meaning = ids(search(app, "sales staff", method="semantic", document_id=ONE))

    expected = {
        unit: sum(1 / (61 + found.index(unit)) for found in (words, meaning) if unit in found)
        for unit in meaning
    }
    assert {item["id"]: item["score"] for item in items} == pytest.approx(expected)
    assert [item["score"] for item in items] == sorted(expected.values(), reverse=True)
    assert len(embedder.asked) == 2  # one call for each of the two searches with meaning


def test_the_reranker_is_a_third_vote(app: FastAPI, reranker: PlannedReranker) -> None:
    hybrid = search(app, "sales", method="hybrid", document_id=TWO).json()["items"]
    items = search(app, "sales", method="reranked", document_id=TWO).json()["items"]

    before = {item["id"]: item["score"] for item in hybrid}
    longest = f"{TWO}#text_1"  # "the weather was fine ."
    gained = {item["id"]: item["score"] - before[item["id"]] for item in items}
    by_length = sorted(reranker.read, key=len, reverse=True)
    assert len(by_length) == len(items) == 4
    assert sorted(gained.values(), reverse=True) == pytest.approx([1 / (61 + n) for n in range(4)])
    assert max(gained, key=lambda unit: gained[unit]) in (longest, f"{TWO}#table_1")
    assert "in millions | revenue | 2020: $ 650" in reranker.read  # with its headers


def test_a_missing_reranker_is_said_and_not_replaced(
    app: FastAPI, reranker: PlannedReranker
) -> None:
    reranker.ready = False
    response = search(app, "sales", method="reranked")

    assert (response.status_code, response.json()["error"]["code"]) == (503, "reranker_not_ready")
    assert search(app, "sales", method="hybrid").status_code == 200


def test_a_search_of_all_pages_joins_after_the_distance(database: Engine) -> None:
    """Otherwise every vector goes through shared memory, and searches at the same time fail."""
    everywhere, one_page = (
        str(nearest_query([0.0] * 1536, "planned", scope, 5).compile(database))
        for scope in (Scope(), Scope(document_id=ONE))
    )

    assert everywhere.startswith("WITH")
    assert "AS MATERIALIZED" in everywhere
    assert "WITH" not in one_page


def test_nothing_fits(app: FastAPI) -> None:
    assert ids(search(app, "xylophone")) == []
    assert ids(search(app, "what is the ?")) == []


def test_keyword_search_needs_no_key(settings: Settings, database: Engine) -> None:
    app = create_app(settings.model_copy(update={"openai_api_key": None}))

    assert ids(search(app, "staff")) == [f"{ONE}#text_1"]
    response = search(app, "staff", method="semantic")
    assert (response.status_code, response.json()["error"]["code"]) == (503, "model_not_configured")


def test_every_paid_search_is_recorded(
    app: FastAPI, embedder: PlannedEmbedder, database: Engine
) -> None:
    with database.begin() as connection:
        connection.execute(text("TRUNCATE llm_call"))
    search(app, "sales", method="semantic")
    embedder.outcome = Outcome.ERROR
    failed = search(app, "sales", method="semantic")
    embedder.over_budget = True
    stopped = search(app, "sales", method="semantic")
    search(app, "sales")

    assert (failed.status_code, failed.json()["error"]["code"]) == (503, "model_unavailable")
    assert (stopped.status_code, stopped.json()["error"]["code"]) == (503, "budget_exceeded")
    with database.connect() as connection:
        rows = connection.execute(text("SELECT outcome, input_tokens, cost_usd FROM llm_call"))
        assert sorted(tuple(row) for row in rows) == [
            ("error", 20, Decimal("0.0000004")),
            ("ok", 20, Decimal("0.0000004")),
        ]


@pytest.mark.parametrize(
    ("change", "status", "code"),
    [
        ({"document_id": "ACME/2020/page_9.pdf"}, 404, "document_not_found"),
        ({"document_id": "zero \x00"}, 422, "invalid_request"),
        ({"question": " "}, 422, "invalid_request"),
        ({"question": "x" * 1001}, 422, "invalid_request"),
        ({"method": "magic"}, 422, "invalid_request"),
        ({"limit": 0}, 422, "invalid_request"),
        ({"limit": 21}, 422, "invalid_request"),
        ({"year": 2020}, 422, "invalid_request"),
    ],
)
def test_bad_requests_cost_nothing(
    app: FastAPI, embedder: PlannedEmbedder, change: dict[str, Any], status: int, code: str
) -> None:
    response = search(app, "sales", **{"method": "semantic", **change})

    assert (response.status_code, response.json()["error"]["code"]) == (status, code)
    assert embedder.asked == []


def test_changed_documents_and_an_incomplete_index(app: FastAPI, database: Engine) -> None:
    """Runs last, because it changes the documents."""
    assert ids(search(app, "zebra")) == []
    with database.begin() as connection:
        save_documents(connection, [*PAGES, page("NEWS/2022/page_1.pdf", "a zebra ran .")])

    assert ids(search(app, "zebra")) == ["NEWS/2022/page_1.pdf#text_0"]
    response = search(app, "sales", method="semantic")
    assert (response.status_code, response.json()["error"]["code"]) == (503, "index_not_ready")
    complete = search(app, "sales", method="semantic", document_id=ONE)
    assert complete.status_code == 200

    with database.begin() as connection:
        connection.execute(text("UPDATE evidence_unit SET search_text = NULL, content_hash = NULL"))
        connection.execute(text("UPDATE document SET page = page"))
    for method in ("keyword", "semantic"):
        response = search(app, "sales", method=method)
        assert (response.status_code, response.json()["error"]["code"]) == (503, "index_not_ready")
