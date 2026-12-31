"""POST /calculate on stored evidence, and strict parameters everywhere (AC-7, AC-9)."""

from typing import Any

import pytest
from app.calculation.program import CalculationError, ErrorCode
from app.core.settings import Settings, load_settings
from app.documents.store import save_documents
from app.ingestion.finqa import RawPage
from app.main import create_app
from app.normalization.pages import build_page
from fastapi.testclient import TestClient
from sqlalchemy import Engine

pytestmark = pytest.mark.integration

URL = "/api/v1/calculate"
ID = "EXMP/2023/page_10.pdf"
NOW = {"kind": "source", "source_id": f"{ID}#table_1_c1", "raw": "650"}
BEFORE = {"kind": "source", "source_id": f"{ID}#table_1_c2", "raw": "500"}


@pytest.fixture(scope="module", autouse=True)
def saved(database: Engine) -> None:
    table = (("in millions", "2023", "2022"), ("revenue", "$ 650", "$ 500"), ("costs", "3", "7"))
    page = RawPage(ID, (), ("a fee of $ 5 million .",), table, table)
    other = RawPage("OTHR/2023/page_1.pdf", (), ("a fee of $ 7 million .",), (("",),), (("",),))
    with database.begin() as connection:
        save_documents(connection, [build_page(page), build_page(other)])


@pytest.fixture(scope="module")
def settings(database: Engine) -> Settings:
    return load_settings().model_copy(update={"db_name": database.url.database})


@pytest.fixture(scope="module")
def client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings), raise_server_exceptions=False)


def program(*steps: tuple[str, list[dict[str, str]]], kind: str = "number") -> dict[str, Any]:
    listed = [{"op": op, "args": args} for op, args in steps]
    return {"program": {"steps": listed, "result_kind": kind}}


def error(response: Any, status: int = 422) -> dict[str, str]:
    assert response.status_code == status, response.text
    body: dict[str, str] = response.json()["error"]
    assert body["request_id"] == response.headers["X-Request-ID"]
    return body


def test_a_program_returns_the_value_with_its_trace(client: TestClient) -> None:
    growth = program(
        ("subtract", [NOW, BEFORE]),
        ("divide", [{"kind": "step", "raw": "#0"}, BEFORE]),
        kind="ratio",
    )
    response = client.post(URL, json=growth)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "value": "0.3",
        "result_kind": "ratio",
        "display": "30%",
        "currency": None,
        "unit_multiplier": "1",
        "formula": "(650 - 500) / 500",
        "steps": [
            {"op": "subtract", "value": "150", "currency": "$", "unit_multiplier": "1000000"},
            {"op": "divide", "value": "0.3", "currency": None, "unit_multiplier": "1"},
        ],
        "citations": [
            {
                "source_id": NOW["source_id"],
                "label": "revenue, 2023",
                "raw": "$ 650",
                "value": "650",
                "currency": "$",
                "unit_multiplier": "1000000",
            },
            {
                "source_id": BEFORE["source_id"],
                "label": "revenue, 2022",
                "raw": "$ 500",
                "value": "500",
                "currency": "$",
                "unit_multiplier": "1000000",
            },
        ],
        "limitations": [],
    }


def test_a_formula_gives_the_same_as_its_program(client: TestClient) -> None:
    body = {"formula": {"name": "growth", "inputs": {"start": BEFORE, "end": NOW}}}
    response = client.post(URL, json=body)

    assert response.status_code == 200, response.text
    assert (response.json()["value"], response.json()["display"]) == ("0.3", "30%")


def test_a_yes_or_no_answer_is_a_json_boolean(client: TestClient) -> None:
    response = client.post(URL, json=program(("greater", [NOW, BEFORE]), kind="boolean"))

    assert response.json()["value"] is True


def test_evidence_can_come_from_two_documents(client: TestClient) -> None:
    fee = {"kind": "source", "source_id": f"{ID}#text_0", "raw": "$ 5 million"}
    other = {"kind": "source", "source_id": "OTHR/2023/page_1.pdf#text_0", "raw": "7"}
    response = client.post(URL, json=program(("add", [fee, other])))

    assert response.json()["display"] == "$ 12 million"


@pytest.mark.parametrize(
    ("body", "code"),
    [
        (program(("power", [NOW, BEFORE])), "unknown_operation"),
        (program(("add", [NOW, {"kind": "step", "raw": "#0"}])), "bad_reference"),
        (program(("add", [NOW, {"kind": "constant", "raw": "3"}])), "unit_mismatch"),
        (
            program(("add", [NOW, {**NOW, "source_id": "NONE/1/page_1.pdf#text_0"}])),
            "missing_operand",
        ),
        (program(("add", [NOW, {**NOW, "source_id": "zero\x00byte#text_0"}])), "missing_operand"),
        (
            {"formula": {"name": "growth", "inputs": {"start": NOW, "end": BEFORE}}},
            "period_mismatch",
        ),
        ({"formula": {"name": "profit", "inputs": {}}}, "unknown_operation"),
    ],
)
def test_a_refused_calculation(client: TestClient, body: dict[str, Any], code: str) -> None:
    assert error(client.post(URL, json=body))["code"] == code


@pytest.mark.parametrize("code", list(ErrorCode))
def test_every_error_code_reaches_the_client(
    client: TestClient, code: ErrorCode, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: object) -> None:
        raise CalculationError(code, "because", 2)

    monkeypatch.setattr("app.api.calculate.calculate", refuse)
    body = error(client.post(URL, json=program(("add", [NOW, BEFORE]))))

    assert (body["code"], body["message"]) == (code.value, "Step 2: because.")


@pytest.mark.parametrize(
    "body",
    [
        {},
        {**program(("add", [NOW, BEFORE])), "formula": {"name": "growth", "inputs": {}}},
        {**program(("add", [NOW, BEFORE])), "extra": 1},
        program(("add", [{**NOW, "value": "650"}, BEFORE])),
        program(("add", [NOW, BEFORE]), kind="percent"),
        program(("add", [{**NOW, "raw": "6" * 101}, BEFORE])),
        program(*[("add", [NOW, BEFORE])] * 101),
        [],
    ],
)
def test_a_wrong_body_is_refused(client: TestClient, body: object) -> None:
    refused = error(client.post(URL, json=body))

    assert refused["code"] == "invalid_request"
    assert "666" not in refused["message"]


def test_every_endpoint_refuses_an_unknown_parameter(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    calls = [(method, path) for path, methods in paths.items() for method in methods]
    assert len(calls) >= 4

    for method, path in calls:
        address = path.replace("{document_id}", ID)
        body = error(client.request(method, f"{address}?year=2009&token=secret", json={}))
        assert body["code"] == "invalid_request", path
        assert "year" in body["message"]
        assert "secret" not in body["message"]


def test_known_parameters_still_work(client: TestClient) -> None:
    response = client.get("/api/v1/documents?ticker=EXMP&fiscal_year=2023&limit=1&offset=0")

    assert response.json()["total"] == 1
