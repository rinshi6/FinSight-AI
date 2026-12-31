"""Shared fixtures. The database is the project's own PostgreSQL container, chosen by .env."""

import logging
import secrets
import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager, suppress

import pytest
import structlog
from app.core.database import create_db_engine, create_owner_engine
from app.core.settings import OwnerSettings, load_owner_settings, load_settings
from database import create_app_login, upgrade
from outside_guard import outside_lookups as outside_lookups  # for every test
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError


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
            # On Linux, close() alone leaves a waiting recv() or accept() in another thread
            # running, so the connection would live on.
            with suppress(OSError):
                each.shutdown(socket.SHUT_RDWR)
            each.close()


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    """Building the application changes the logging of the whole process."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)
    structlog.reset_defaults()
    structlog.contextvars.clear_contextvars()


@pytest.fixture(scope="session")
def owner_settings() -> OwnerSettings:
    return load_owner_settings()


@pytest.fixture(scope="session")
def engine(owner_settings: OwnerSettings) -> Iterator[Engine]:
    """The owner's connection, which may do everything."""
    engine = create_owner_engine(owner_settings)
    problem = None
    try:
        engine.connect().close()
    except OperationalError as error:
        problem = error.orig
    # Checked outside the except block, so the message is not buried under tracebacks.
    if problem:
        # Fail, not skip: a skipped test looks like a passing one.
        pytest.fail(
            f"No usable database at {owner_settings.db_host}:{owner_settings.db_port} ({problem}). "
            "Start it with: docker compose up -d --wait",
            pytrace=False,
        )
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def app_login(engine: Engine, owner_settings: OwnerSettings) -> None:
    """Make sure the API's login exists, with the password from .env."""
    create_app_login(owner_settings)


@contextmanager
def temporary_database(server_engine: Engine, settings: OwnerSettings) -> Iterator[Engine]:
    """A new database on the same server, so no test touches the loaded data."""
    name = f"finsight_test_{secrets.token_hex(4)}"
    # A database cannot be created or dropped inside a transaction.
    with server_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as server:
        server.execute(text(f"CREATE DATABASE {name}"))
        temporary = create_owner_engine(settings, database=name)
        try:
            yield temporary
        finally:
            temporary.dispose()
            server.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))


@pytest.fixture
def empty_database(
    engine: Engine, owner_settings: OwnerSettings, app_login: None
) -> Iterator[Engine]:
    with temporary_database(engine, owner_settings) as temporary:
        yield temporary


@pytest.fixture(scope="module")
def database(engine: Engine, owner_settings: OwnerSettings, app_login: None) -> Iterator[Engine]:
    """The owner's connection to a database with tables, shared by the tests of one file."""
    with temporary_database(engine, owner_settings) as temporary:
        upgrade(temporary)
        yield temporary


@pytest.fixture(scope="module")
def app_engine(database: Engine) -> Iterator[Engine]:
    """The API's connection to that same database."""
    settings = load_settings().model_copy(update={"db_name": database.url.database})
    engine = create_db_engine(settings)
    yield engine
    engine.dispose()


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


@pytest.fixture
def proxy(owner_settings: OwnerSettings) -> Iterator[FreezableProxy]:
    """Stands between the application and the database, and can freeze or stop."""
    proxy = FreezableProxy((owner_settings.db_host, owner_settings.db_port))
    yield proxy
    proxy.close()
