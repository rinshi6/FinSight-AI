"""Every error has one format, gives the request ID and no internal detail (AC-4)."""

import json
from typing import Annotated, Any

import psycopg
import pytest
from app.core.errors import ApiError
from app.core.settings import Settings
from app.main import create_app
from fastapi import Query
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError, ProgrammingError

PRIVATE = "private-detail"


def build_client() -> TestClient:
    app = create_app(Settings(_env_file=None, db_app_password=SecretStr(PRIVATE)))

    @app.get("/numbers")
    def numbers(
        limit: Annotated[int, Query(ge=1)] = 1, year: Annotated[int, Query()] = 2020
    ) -> int:
        return limit + year

    @app.get("/own")
    def own() -> None:
        raise ApiError(404, "document_not_found", "There is no document with this ID.")

    @app.get("/crash")
    def crash() -> None:
        raise RuntimeError(PRIVATE)

    @app.get("/down")
    def down() -> None:
        raise OperationalError(f"SELECT '{PRIVATE}'", {}, psycopg.OperationalError("no route"))

    @app.get("/no-tables")
    def no_tables() -> None:
        cause = psycopg.errors.UndefinedTable('relation "document" does not exist')
        raise ProgrammingError(f"SELECT '{PRIVATE}'", {}, cause)

    @app.get("/bad-sql")
    def bad_sql() -> None:
        raise ProgrammingError("SELEC", {}, psycopg.errors.SyntaxError(PRIVATE))

    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("method", "path", "status", "code"),
    [
        ("GET", "/api/v1/nothing-here", 404, "not_found"),
        ("GET", "/own", 404, "document_not_found"),
        ("POST", "/api/v1/health", 405, "method_not_allowed"),
        ("GET", f"/numbers?limit={PRIVATE}", 422, "invalid_request"),
        ("GET", "/crash", 500, "internal_error"),
        ("GET", "/bad-sql", 500, "internal_error"),
        ("GET", "/down", 503, "database_unavailable"),
        ("GET", "/no-tables", 503, "database_unavailable"),
    ],
)
def test_every_error_has_the_same_format(method: str, path: str, status: int, code: str) -> None:
    response = build_client().request(method, path)

    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "request_id"}
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    assert body["error"]["request_id"] == response.headers["x-request-id"]
    assert PRIVATE not in response.text


def test_invalid_request_names_every_wrong_parameter() -> None:
    response = build_client().get("/numbers", params={"limit": 0, "year": "soon"})

    message = response.json()["error"]["message"]
    assert "limit: " in message
    assert "year: " in message
    assert "soon" not in message


def test_wrong_method_still_says_what_is_allowed() -> None:
    """The HTTP standard requires this header on a 405."""
    assert "GET" in build_client().post("/api/v1/health").headers["allow"]


@pytest.mark.parametrize(
    ("path", "reason"), [("/down", "no route"), ("/no-tables", "does not exist")]
)
def test_the_log_says_what_is_wrong_with_the_database(
    capsys: pytest.CaptureFixture[str], path: str, reason: str
) -> None:
    response = build_client().get(path)

    lines: list[dict[str, Any]] = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    [line] = [line for line in lines if line["event"] == "database_unavailable"]
    assert reason in line["reason"]
    assert line["request_id"] == response.headers["x-request-id"]
    assert PRIVATE not in json.dumps(line)


def test_health_keeps_its_own_form(monkeypatch: pytest.MonkeyPatch) -> None:
    """It reports a status. A monitoring tool needs to see which part is down."""
    monkeypatch.setattr("app.api.health.pgvector_available", lambda engine: False)

    response = build_client().get("/api/v1/health")

    assert response.status_code == 503
    assert set(response.json()) == {"status", "checks"}
