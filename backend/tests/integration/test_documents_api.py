"""Listing and reading documents through the API (AC-3, AC-4, AC-8, AC-9)."""

import time
from typing import Any

import pytest
from app.core.settings import Settings, load_settings
from app.documents.store import save_documents
from app.ingestion.finqa import RawPage
from app.main import create_app
from app.normalization.pages import build_page
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

pytestmark = pytest.mark.integration

URL = "/api/v1/documents"
ID = "EXMP/2023/page_10.pdf"
OTHERS = [f"OTHR/{year}/page_{n}.pdf" for year in (2001, 2002) for n in (1, 2, 10)]
ALL = sorted([ID, *OTHERS])


@pytest.fixture(scope="module", autouse=True)
def saved(database: Engine) -> None:
    table = (
        ("( in millions )", "2023", "change"),
        ("revenue", "$ 650.10", "23.60% ( 23.60 % )"),
        ("tiny", "0.0000001", ""),
    )
    first = RawPage(ID, ("revenue grew 23.6% .",), ("see note 14 .",), table, table)
    others = [RawPage(each, ("nothing here .",), (), (("",),), (("",),)) for each in OTHERS]
    with database.begin() as connection:
        save_documents(connection, [build_page(page) for page in (first, *others)])


@pytest.fixture(scope="module")
def settings(database: Engine) -> Settings:
    return load_settings().model_copy(update={"db_name": database.url.database})


@pytest.fixture(scope="module")
def client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings), raise_server_exceptions=False)


def listed(client: TestClient, **parameters: object) -> dict[str, Any]:
    response = client.get(URL, params=parameters)  # type: ignore[arg-type]
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


@pytest.mark.parametrize("limit", [1, 3, 100])
def test_walking_through_the_list_gives_every_document_once(client: TestClient, limit: int) -> None:
    found: list[str] = []
    while True:
        page = listed(client, limit=limit, offset=len(found))
        assert (page["total"], page["limit"], page["offset"]) == (len(ALL), limit, len(found))
        if not page["items"]:
            break
        assert len(page["items"]) <= limit
        found += [item["id"] for item in page["items"]]

    assert found == ALL


def test_list_defaults_and_fields(client: TestClient) -> None:
    page = listed(client)

    assert (page["limit"], page["offset"]) == (50, 0)
    assert page["items"][0] == {
        "id": ID,
        "source": "finqa",
        "ticker": "EXMP",
        "fiscal_year": 2023,
        "page": 10,
    }


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({"ticker": "EXMP"}, [ID]),
        ({"fiscal_year": 2002}, sorted(OTHERS[3:])),
        ({"ticker": "OTHR", "fiscal_year": 2001}, sorted(OTHERS[:3])),
        ({"ticker": "EXMP", "fiscal_year": 2001}, []),
        ({"ticker": "' OR 1=1 --"}, []),
    ],
)
def test_filters(client: TestClient, filters: dict[str, object], expected: list[str]) -> None:
    page = listed(client, **filters)

    assert [item["id"] for item in page["items"]] == expected
    assert page["total"] == len(expected)


@pytest.mark.parametrize("path", [f"{URL}/{ID}", f"{URL}/{ID.replace('/', '%2F')}"])
def test_one_document_with_its_evidence(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert response.status_code == 200
    body = response.json()
    assert [unit["id"].removeprefix(f"{ID}#") for unit in body["evidence"]] == [
        "text_0",
        "table_0",
        "table_1",
        "table_2",
        "text_1",
    ]
    cells = {
        cell["id"].removeprefix(f"{ID}#"): cell for u in body["evidence"] for cell in u["cells"]
    }
    assert cells["table_1_c1"] == {
        "id": f"{ID}#table_1_c1",
        "row_label": "revenue",
        "column_label": "2023",
        "raw": "$ 650.10",
        "value": "650.10",  # as text, with every digit
        "is_percent": False,
        "currency": "$",
        "unit_multiplier": "1000000",
        "unit_source": f"{ID}#table_0",
        "no_value_reason": None,
    }
    assert (cells["table_1_c2"]["value"], cells["table_1_c2"]["is_percent"]) == ("0.2360", True)
    assert cells["table_2_c1"]["value"] == "0.0000001"  # Python alone would write 1E-7
    assert (cells["table_2_c2"]["value"], cells["table_2_c2"]["no_value_reason"]) == (None, "empty")


def fields(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value).union(*(fields(each) for each in value.values()))
    if isinstance(value, list):
        return set().union(*(fields(each) for each in value))
    return set()


def test_responses_hold_only_allowed_fields(client: TestClient) -> None:
    """Nothing about questions or answers may appear here (constitution, rule 2)."""
    document = {"id", "source", "ticker", "fiscal_year", "page"}
    evidence = {"evidence", "kind", "text", "cells"}
    cell = {"row_label", "column_label", "raw", "value", "is_percent", "currency"}
    cell |= {"unit_multiplier", "unit_source", "no_value_reason"}

    assert fields(listed(client)) == document | {"items", "total", "limit", "offset"}
    assert fields(client.get(f"{URL}/{ID}").json()) == document | evidence | cell


@pytest.mark.parametrize(
    "query",
    [
        "limit=0",
        "limit=101",
        "limit=x",
        "offset=-1",
        "offset=99999999999999999999",
        "fiscal_year=1000000000000",
        "fiscal_year=-5",
        "ticker=%00",
        "ticker=",
    ],
)
def test_odd_parameters_are_refused_and_named(client: TestClient, query: str) -> None:
    response = client.get(f"{URL}?{query}")

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert error["message"].startswith(query.split("=")[0])


@pytest.mark.parametrize(
    ("document_id", "status", "code"),
    [
        ("EXMP/2023/page_99.pdf", 404, "document_not_found"),
        ("EXMP", 404, "document_not_found"),
        ("%00", 422, "invalid_request"),
        ("x" * 1000, 422, "invalid_request"),
    ],
)
def test_unknown_documents(client: TestClient, document_id: str, status: int, code: str) -> None:
    response = client.get(f"{URL}/{document_id}")

    assert (response.status_code, response.json()["error"]["code"]) == (status, code)


@pytest.mark.timing
@pytest.mark.parametrize("path", [URL, f"{URL}/{ID}"])
@pytest.mark.parametrize("port_fixture", ["silent_port", "closed_port"])
def test_unreachable_database_gives_503_within_3_seconds(
    request: pytest.FixtureRequest, settings: Settings, port_fixture: str, path: str
) -> None:
    port = request.getfixturevalue(port_fixture)
    assert_unavailable(TestClient(create_app(settings.model_copy(update={"db_port": port}))), path)


@pytest.mark.timing
def test_database_that_stops_later_gives_503_within_3_seconds(
    settings: Settings, proxy: Any
) -> None:
    """The pool still holds a connection that was fine a moment ago."""
    client = TestClient(create_app(settings.model_copy(update={"db_port": proxy.port})))
    assert client.get(URL).status_code == 200

    proxy.close()

    assert_unavailable(client, URL)


def assert_unavailable(client: TestClient, path: str) -> None:
    start = time.perf_counter()
    response = client.get(path)
    seconds = time.perf_counter() - start

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "database_unavailable"
    assert error["message"] == "The database is not available. Try again later."
    assert seconds < 3


def test_a_restarted_database_is_used_again(client: TestClient, database: Engine) -> None:
    assert client.get(URL).status_code == 200
    with database.begin() as connection:  # what a restart does to open connections
        connection.execute(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = current_database() AND usename = 'finsight_app'"
            )
        )

    assert client.get(URL).status_code == 200


def test_missing_tables_give_503(empty_database: Engine, settings: Settings) -> None:
    name = empty_database.url.database
    assert_unavailable(TestClient(create_app(settings.model_copy(update={"db_name": name}))), URL)
