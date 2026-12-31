"""Integration tests use the project's own PostgreSQL container, chosen by .env."""

from collections.abc import Iterator

import pytest
from app.core.database import create_db_engine
from app.core.settings import load_settings
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    settings = load_settings()
    engine = create_db_engine(settings)
    problem = None
    try:
        engine.connect().close()
    except OperationalError as error:
        problem = error.orig
    # Checked outside the except block, so the message is not buried under tracebacks.
    if problem:
        # Fail, not skip: a skipped test looks like a passing one.
        pytest.fail(
            f"No usable database at {settings.db_host}:{settings.db_port} ({problem}). "
            "Start it with: docker compose up -d --wait",
            pytrace=False,
        )
    yield engine
    engine.dispose()
