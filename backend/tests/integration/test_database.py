"""The project's container offers PostgreSQL 18 with a working pgvector (AC-3)."""

import pytest
from app.core.database import pgvector_available
from sqlalchemy import Engine, text

pytestmark = pytest.mark.integration


def test_server_is_postgresql_18(engine: Engine) -> None:
    with engine.connect() as connection:
        version = connection.scalar(text("SHOW server_version_num"))

    assert int(version) // 10000 == 18


def test_pgvector_can_be_created_and_used(engine: Engine) -> None:
    with engine.connect() as connection:
        # PostgreSQL can undo CREATE EXTENSION, so the test leaves nothing behind.
        with connection.begin() as transaction:
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            distance = connection.scalar(text("SELECT '[0,0]'::vector <-> '[3,4]'::vector"))
            transaction.rollback()

    assert distance == 5


def test_pgvector_is_reported_as_available(engine: Engine) -> None:
    assert pgvector_available(engine) is True
