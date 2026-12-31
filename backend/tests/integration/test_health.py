"""The health endpoint is right when all is well, and quick when it is not (AC-3, AC-5)."""

import threading
import time
from typing import Any

import httpx2
import pytest
from app.core.settings import Settings, load_settings
from app.main import create_app
from fastapi.testclient import TestClient
from pydantic import SecretStr

URL = "/api/v1/health"
FAKE_SECRET = "fake-secret-for-tests"  # noqa: S105 - not a real secret
HEALTHY = {"status": "ok", "checks": {"database": "ok", "pgvector": "ok"}}
DATABASE_DOWN = {
    "status": "unavailable",
    "checks": {"database": "unavailable", "pgvector": "unknown"},
}


def client_for_port(port: int) -> TestClient:
    settings = Settings(
        _env_file=None,
        db_host="127.0.0.1",
        db_port=port,
        db_name="private-name",
        db_app_password=SecretStr(FAKE_SECRET),
    )
    return TestClient(create_app(settings))


def timed_get(client: TestClient) -> tuple[httpx2.Response, float]:
    start = time.perf_counter()
    response = client.get(URL)
    return response, time.perf_counter() - start


@pytest.mark.timing
@pytest.mark.parametrize("port_fixture", ["silent_port", "closed_port"])
def test_unreachable_database_gives_503_within_3_seconds(
    request: pytest.FixtureRequest, capsys: pytest.CaptureFixture[str], port_fixture: str
) -> None:
    port = request.getfixturevalue(port_fixture)

    response, seconds = timed_get(client_for_port(port))

    assert response.status_code == 503
    assert response.json() == DATABASE_DOWN  # exact, so no host, user or error text
    assert seconds < 3
    logs = capsys.readouterr().out
    assert "health_check_failed" in logs  # the operator can still find the reason
    assert FAKE_SECRET not in logs


@pytest.mark.integration
def test_healthy_database_gives_200(app_login: None) -> None:
    response = TestClient(create_app(load_settings())).get(URL)

    assert response.status_code == 200
    assert response.json() == HEALTHY


@pytest.mark.integration
@pytest.mark.timing
def test_database_that_freezes_later_gives_503_within_3_seconds(
    app_login: None, proxy: Any
) -> None:
    """The connect timeout does not protect a connection that is already open."""
    settings = load_settings().model_copy(update={"db_port": proxy.port})
    client = TestClient(create_app(settings))
    assert client.get(URL).status_code == 200
    proxy.frozen.set()
    # Unfreezing cannot help a stuck check, so closing the sockets ends a hang.
    rescue = threading.Timer(8, proxy.close)
    rescue.start()
    response, seconds = timed_get(client)
    rescue.cancel()

    assert seconds < 3
    assert (response.status_code, response.json()) == (503, DATABASE_DOWN)


def test_missing_pgvector_is_named(monkeypatch: pytest.MonkeyPatch) -> None:
    """The database works but is the wrong image, so only pgvector is at fault."""
    monkeypatch.setattr("app.api.health.pgvector_available", lambda engine: False)

    response = client_for_port(1).get(URL)

    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "checks": {"database": "ok", "pgvector": "unavailable"},
    }
