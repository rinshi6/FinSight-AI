"""POST /verify: the checks for a program from outside, and for a number in a report (AC-7)."""

from typing import Any

import pytest
from app.core.settings import load_settings
from app.documents.store import save_documents
from app.ingestion.finqa import RawPage
from app.main import create_app
from app.normalization.pages import build_page
from fastapi.testclient import TestClient
from sqlalchemy import Engine

pytestmark = pytest.mark.integration

URL = "/api/v1/verify"
ID = "EXMP/2023/page_10.pdf"
NOW = {"kind": "source", "source_id": f"{ID}#table_1_c1", "raw": "650"}
BEFORE = {"kind": "source", "source_id": f"{ID}#table_1_c2", "raw": "500"}
GROWTH = {
    "steps": [
        {"op": "subtract", "args": [NOW, BEFORE]},
        {"op": "divide", "args": [{"kind": "step", "raw": "#0"}, BEFORE]},
    ],
    "result_kind": "ratio",
}


@pytest.fixture(scope="module")
def client(database: Engine) -> TestClient:
    table = (("in millions", "2023", "2022"), ("revenue", "$ 650", "$ 500"))
    with database.begin() as connection:
        save_documents(connection, [build_page(RawPage(ID, (), (), table, table))])
    settings = load_settings().model_copy(update={"db_name": database.url.database})
    return TestClient(create_app(settings), raise_server_exceptions=False)


def check(client: TestClient, **changes: Any) -> dict[str, Any]:
    response = client.post(URL, json={"program": GROWTH, **changes})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def failed(body: dict[str, Any]) -> dict[str, str]:
    assert body["passed"] is all(each["passed"] for each in body["checks"])
    return {each["name"]: each["detail"] for each in body["checks"] if not each["passed"]}


def test_a_right_number_passes(client: TestClient) -> None:
    body = check(client, question="revenue growth from 2022 to 2023?", claimed="30%")

    assert failed(body) == {}
    assert len(body["checks"]) == 7
    assert body["calculation"]["display"] == "30%"


def test_a_wrong_number_fails_with_the_right_one(client: TestClient) -> None:
    assert "30%" in failed(check(client, claimed="23%"))["claimed_number"]


def test_without_a_question_only_the_hard_checks_run(client: TestClient) -> None:
    names = [each["name"] for each in check(client)["checks"]]
    assert names == ["sources", "recalculation"]


def test_a_number_that_the_source_does_not_have(client: TestClient) -> None:
    wrong = {"steps": [{"op": "add", "args": [NOW | {"raw": "560"}, BEFORE]}]}
    body = check(client, program=wrong | {"result_kind": "number"}, claimed="1060")

    assert body["calculation"] is None
    assert failed(body).keys() == {"calculation"}
    assert "Step 1" in failed(body)["calculation"]


@pytest.mark.parametrize("claimed", ["about a third", "1 or 2", ""])
def test_a_claim_must_be_one_number(client: TestClient, claimed: str) -> None:
    response = client.post(URL, json={"program": GROWTH, "claimed": claimed})
    assert (response.status_code, response.json()["error"]["code"]) == (422, "invalid_request")
