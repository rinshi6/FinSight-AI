"""Database engines, bulk loading, and the question the health check asks."""

from collections.abc import Iterable, Sequence
from typing import Any

from pydantic import SecretStr
from sqlalchemy import URL, Connection, Engine, NullPool, Table, Text, create_engine, text

from app.core.settings import DatabaseSettings, OwnerSettings, Settings

CONNECT_TIMEOUT_SECONDS = 2
APP_LOGIN = "finsight_app"

# IDs sort by character code, so their order is the same on every server.
ID = Text(collation="C")

# Predictable names, so that a migration can refer to each constraint.
CONSTRAINT_NAMES = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
}


def create_db_engine(settings: Settings, *, pooled: bool = True) -> Engine:
    """Create the API's engine, which uses a login that cannot read the labels.

    It connects on first use, so this works while the database is down.

    An unpooled engine opens a new connection each time. Only connecting has a time limit, so
    a reused connection would wait forever for a database that has frozen.
    """
    return _create(settings, APP_LOGIN, settings.db_app_password, pooled=pooled)


def create_owner_engine(settings: OwnerSettings, database: str | None = None) -> Engine:
    """Create an engine for setup, loading and tests. The owner may do everything."""
    return _create(settings, settings.db_user, settings.db_password, database, pooled=False)


def _create(
    settings: DatabaseSettings,
    user: str,
    password: SecretStr,
    database: str | None = None,
    *,
    pooled: bool,
) -> Engine:
    url = URL.create(  # escapes special characters in the password
        "postgresql+psycopg",
        username=user,
        password=password.get_secret_value(),
        host=settings.db_host,
        port=settings.db_port,
        database=database or settings.db_name,
    )
    return create_engine(
        url,
        poolclass=None if pooled else NullPool,
        connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS},
        pool_pre_ping=True,  # replaces connections that died when the container restarted
    )


def copy_rows(connection: Connection, table: Table, rows: Iterable[Sequence[Any]]) -> None:
    """Add many rows with PostgreSQL's COPY, which is about three times as fast as INSERT.

    Each row holds one value per column, in the order of the table's description.
    """
    columns = ", ".join(column.name for column in table.columns)
    driver: Any = connection.connection.driver_connection
    with driver.cursor() as cursor:
        with cursor.copy(f"COPY {table.fullname} ({columns}) FROM STDIN") as copy:
            for row in rows:
                copy.write_row(row)


def pgvector_available(engine: Engine) -> bool:
    """Ask whether pgvector can be used. Raises OperationalError if the database is down."""
    query = text("SELECT EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'vector')")
    with engine.connect() as connection:
        return bool(connection.scalar(query))
