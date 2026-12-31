"""The health endpoint is right when all is well, and quick when it is not (AC-3, AC-5)."""

import socket
import threading
import time
from collections.abc import Iterator

import httpx2
import pytest
from app.core.settings import Settings, load_settings
from app.main import create_app
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine

URL = "/api/v1/health"
FAKE_SECRET = "fake-secret-for-tests"  # noqa: S105 - not a real secret
HEALTHY = {"status": "ok", "checks": {"database": "ok", "pgvector": "ok"}}
DATABASE_DOWN = {
    "status": "unavailable",
    "checks": {"database": "unavailable", "pgvector": "unknown"},
}


class FreezableProxy:
    """Passes traffic to the database until frozen. Then it stays connected but silent."""

    def __init__(self, target: tuple[str, int]) -> None:
        self.target = target
        self.frozen = threading.Event()
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.port: int = self.listener.getsockname()[1]
        self.sockets = [self.listener]
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self) -> None:
        while True:
            try:
                client, _ = self.listener.accept()
            except OSError:  # closed at the end of the test
                return
            server = socket.create_connection(self.target)
            self.sockets += [client, server]
            for pair in ((client, server), (server, client)):
                threading.Thread(target=self.forward, args=pair, daemon=True).start()

    def forward(self, source: socket.socket, destination: socket.socket) -> None:
        try:
            while data := source.recv(65536):
                if not self.frozen.is_set():
                    destination.sendall(data)
            destination.shutdown(socket.SHUT_WR)
        except OSError:
            pass

    def close(self) -> None:
        for each in self.sockets:
            each.close()


@pytest.fixture
def silent_port() -> Iterator[int]:
    """A server that accepts connections and never answers."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        yield server.getsockname()[1]


@pytest.fixture
def closed_port() -> int:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port: int = server.getsockname()[1]
    return port


def client_for_port(port: int) -> TestClient:
    settings = Settings(
        _env_file=None,
        db_host="127.0.0.1",
        db_port=port,
        db_name="private-name",
        db_user="private-user",
        db_password=SecretStr(FAKE_SECRET),
    )
    return TestClient(create_app(settings))


def timed_get(client: TestClient) -> tuple[httpx2.Response, float]:
    start = time.perf_counter()
    response = client.get(URL)
    return response, time.perf_counter() - start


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
def test_healthy_database_gives_200(engine: Engine) -> None:
    response = TestClient(create_app(load_settings())).get(URL)

    assert response.status_code == 200
    assert response.json() == HEALTHY


@pytest.mark.integration
def test_database_that_freezes_later_gives_503_within_3_seconds(engine: Engine) -> None:
    """The connect timeout does not protect a connection that is already open."""
    settings = load_settings()
    proxy = FreezableProxy((settings.db_host, settings.db_port))
    client = TestClient(create_app(settings.model_copy(update={"db_port": proxy.port})))
    try:
        assert client.get(URL).status_code == 200
        proxy.frozen.set()
        # Unfreezing cannot help a stuck check, so closing the sockets ends a hang.
        rescue = threading.Timer(8, proxy.close)
        rescue.start()
        response, seconds = timed_get(client)
        rescue.cancel()
    finally:
        proxy.close()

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
