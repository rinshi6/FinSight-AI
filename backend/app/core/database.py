"""Database engine and the question the health check asks."""

from sqlalchemy import URL, Engine, NullPool, create_engine, text

from app.core.settings import Settings

CONNECT_TIMEOUT_SECONDS = 2


def create_db_engine(settings: Settings, *, pooled: bool = True) -> Engine:
    """Create the engine. It connects on first use, so this works while the database is down.

    An unpooled engine opens a new connection each time. Only connecting has a time limit, so
    a reused connection would wait forever for a database that has frozen.
    """
    url = URL.create(  # escapes special characters in the password
        "postgresql+psycopg",
        username=settings.db_user,
        password=settings.db_password.get_secret_value(),
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
    )
    return create_engine(
        url,
        poolclass=None if pooled else NullPool,
        connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS},
        pool_pre_ping=True,  # replaces connections that died when the container restarted
    )


def pgvector_available(engine: Engine) -> bool:
    """Ask whether pgvector can be used. Raises OperationalError if the database is down."""
    query = text("SELECT EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'vector')")
    with engine.connect() as connection:
        return bool(connection.scalar(query))
