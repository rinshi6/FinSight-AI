"""Set up the project's database: uv run python scripts/database.py upgrade

upgrade    creates the login that the API uses, and brings the tables to the newest
           structure. Running it again does no harm.
rollback   removes the tables and everything in them. It needs --delete-all-data.
"""

import argparse
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from alembic import command
from alembic.config import Config
from app.core.database import APP_LOGIN, create_owner_engine
from app.core.settings import OwnerSettings, SettingsError, load_owner_settings
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError

MIGRATIONS = Path(__file__).resolve().parent.parent / "backend" / "migrations"
NO_SPECIAL_RIGHTS = "LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS"


def create_app_login(settings: OwnerSettings) -> None:
    """Create the API's login, or give the existing one the password from .env."""
    # Logins belong to the whole server. Everyone meets in the same database, because
    # PostgreSQL's locks count per database.
    engine = create_owner_engine(settings, database="postgres")
    exists = text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :name)")
    with engine.begin() as connection:
        # Two programs changing one login at the same time would fail, so they take turns.
        connection.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:name))"), {"name": APP_LOGIN}
        )
        verb = "ALTER" if connection.scalar(exists, {"name": APP_LOGIN}) else "CREATE"
        # Hashed here, because the server may write a failed statement to its log.
        driver: Any = connection.connection.driver_connection
        hashed = driver.pgconn.encrypt_password(
            settings.db_app_password.get_secret_value().encode(),
            APP_LOGIN.encode(),
            b"scram-sha-256",
        ).decode()
        connection.exec_driver_sql(
            f"{verb} ROLE {APP_LOGIN} {NO_SPECIAL_RIGHTS} PASSWORD '{hashed}'"
        )


def migrate(engine: Engine, run: Callable[..., object], *arguments: str) -> None:
    """Run an Alembic command. If it fails, the database stays as it was."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS).replace("%", "%%"))
    config.set_main_option("path_separator", "os")
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        run(config, *arguments)


def upgrade(engine: Engine) -> None:
    migrate(engine, command.upgrade, "head")


def rollback(engine: Engine) -> None:
    migrate(engine, command.downgrade, "base")


def main() -> int:
    parser = argparse.ArgumentParser(description="Set up the project's database.")
    parser.add_argument("command", choices=["upgrade", "rollback"])
    parser.add_argument("--delete-all-data", action="store_true", help="needed for rollback")
    arguments = parser.parse_args()
    if arguments.command == "rollback" and not arguments.delete_all_data:
        parser.error("rollback deletes every loaded row. If you want that, add --delete-all-data")
    try:
        settings = load_owner_settings()
        engine = create_owner_engine(settings)
        if arguments.command == "rollback":
            rollback(engine)
            print(f"All tables are removed from {settings.db_name}.")
            return 0
        create_app_login(settings)
        upgrade(engine)
    except SettingsError as error:
        print(error, file=sys.stderr)
        return 1
    except OperationalError as error:
        print(f"Cannot use the database: {error.orig}", file=sys.stderr)
        return 1
    print(f"The API's login, {APP_LOGIN}, is ready.")
    print(f"The tables in {settings.db_name} are up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
