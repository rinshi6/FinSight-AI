"""Fixtures for tests that use the project's own PostgreSQL container, chosen by .env."""

import secrets
from collections.abc import Iterator

import pytest
from app.core.database import create_owner_engine
from app.core.settings import OwnerSettings, load_owner_settings
from database import create_app_login
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError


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


@pytest.fixture
def empty_database(
    engine: Engine, owner_settings: OwnerSettings, app_login: None
) -> Iterator[Engine]:
    """A new database on the same server, so no test touches the loaded data."""
    name = f"finsight_test_{secrets.token_hex(4)}"
    # A database cannot be created or dropped inside a transaction.
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as server:
        server.execute(text(f"CREATE DATABASE {name}"))
        temporary = create_owner_engine(owner_settings, database=name)
        try:
            yield temporary
        finally:
            temporary.dispose()
            server.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
