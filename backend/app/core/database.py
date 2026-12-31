"""Database engine and the question the health check asks."""

from sqlalchemy import URL, Engine, create_engine, text

from app.core.settings import Settings

CONNECT_TIMEOUT_SECONDS = 2


def create_db_engine(settings: Settings) -> Engine:
    """Create the engine. It connects on first use, so this works while the database is down."""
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
        connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS},
        pool_pre_ping=True,  # replaces connections that died when the container restarted
    )


def pgvector_available(engine: Engine) -> bool:
    """Ask whether pgvector can be used. Raises OperationalError if the database is down."""
    query = text("SELECT EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'vector')")
    with engine.connect() as connection:
        return bool(connection.scalar(query))
