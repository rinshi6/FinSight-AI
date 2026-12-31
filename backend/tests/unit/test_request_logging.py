"""Every response has a request ID, and the logs carry the same one (behaviour 8, AC-7)."""

import json
import logging
import threading
import time
from collections.abc import Iterator
from typing import Any

import httpx2
import pytest
import structlog
import uvicorn
from app.core.settings import Settings
from app.main import create_app
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

FAKE_SECRET = "fake-secret-for-tests"  # noqa: S105 - not a real secret


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)
    structlog.reset_defaults()
    structlog.contextvars.clear_contextvars()


def build_app(log_level: str = "INFO") -> FastAPI:
    app = create_app(
        Settings(_env_file=None, db_app_password=SecretStr(FAKE_SECRET), log_level=log_level)
    )

    @app.get("/ok")
    def ok() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/crash")
    def crash() -> None:
        password = FAKE_SECRET  # a local variable, which some log formatters print
        raise RuntimeError(f"internal detail, {len(password)} characters")

    return app


def log_lines(capsys: pytest.CaptureFixture[str], event: str = "request") -> list[dict[str, Any]]:
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    return [line for line in lines if event in line["event"]]


@pytest.mark.parametrize(("path", "status"), [("/ok", 200), ("/missing", 404), ("/crash", 500)])
def test_response_and_log_share_an_id(
    capsys: pytest.CaptureFixture[str], path: str, status: int
) -> None:
    response = TestClient(build_app(), raise_server_exceptions=False).get(path)

    assert response.status_code == status
    [line] = log_lines(capsys)
    assert len(line["request_id"]) == 32
    assert line["request_id"] == response.headers["x-request-id"]
    assert (line["method"], line["path"], line["status"]) == ("GET", path, status)
    assert line["duration_ms"] >= 0


def test_ids_are_unique_and_never_taken_from_the_client() -> None:
    client = TestClient(build_app())

    ids = {
        client.get("/ok", headers={"X-Request-ID": "mine"}).headers["x-request-id"] for _ in "ab"
    }

    assert len(ids) == 2
    assert "mine" not in ids


def test_crash_response_gives_the_id_but_no_detail() -> None:
    response = TestClient(build_app(), raise_server_exceptions=False).get("/crash")

    error = response.json()["error"]
    assert error["code"] == "internal_error"
    assert error["request_id"] == response.headers["x-request-id"]
    assert "internal detail" not in response.text


def test_crash_traceback_has_the_id_on_a_real_server(capsys: pytest.CaptureFixture[str]) -> None:
    """The server, not our code, logs the traceback, so only a real server can prove this."""
    config = uvicorn.Config(build_app(), host="127.0.0.1", port=0, log_config=None)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run)
    thread.start()
    try:
        deadline = time.monotonic() + 5
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        url = f"http://127.0.0.1:{port}/crash?token={FAKE_SECRET}"
        response = httpx2.get(url, trust_env=False)
    finally:
        server.should_exit = True
        thread.join(timeout=5)

    lines = log_lines(capsys, event="")
    [crash] = [line for line in lines if line["event"].startswith("Exception in ASGI")]
    assert crash["request_id"] == response.headers["x-request-id"]
    assert "RuntimeError: internal detail" in crash["exception"]
    assert FAKE_SECRET not in json.dumps(lines)


def test_query_string_is_not_logged(capsys: pytest.CaptureFixture[str]) -> None:
    TestClient(build_app()).get("/ok", params={"token": FAKE_SECRET})

    [line] = log_lines(capsys)
    assert FAKE_SECRET not in json.dumps(line)


def test_logged_settings_hide_secrets(capsys: pytest.CaptureFixture[str]) -> None:
    build_app()
    settings = Settings(_env_file=None, db_app_password=SecretStr(FAKE_SECRET))

    structlog.get_logger().info("started", settings=settings)

    [line] = log_lines(capsys, event="started")
    assert "db_app_password" in line["settings"]
    assert FAKE_SECRET not in json.dumps(line)


def test_log_level_is_respected(capsys: pytest.CaptureFixture[str]) -> None:
    TestClient(build_app(log_level="WARNING")).get("/ok")

    assert log_lines(capsys) == []
