"""Set up the project's database: uv run python scripts/database.py upgrade

upgrade    creates the login that the API uses, and brings the tables to the newest
           structure. Running it again does no harm.
load       replaces the pages, the questions, and the train and dev labels with those in
           data/processed/. If anything fails, the earlier rows stay.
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
from app.documents.store import save_documents
from app.evaluation.labels import Label
from app.evaluation.store import STORED_LABELS, save_questions
from app.ingestion.finqa import DatasetError, Question
from app.normalization.pages import Page
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS = ROOT / "backend" / "migrations"
PROCESSED = ROOT / "data" / "processed"
TABLES = ("document", "evidence_unit", "table_cell", "eval.question", "eval.label")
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


def load(engine: Engine, processed: Path) -> dict[str, int]:
    """Replace the loaded data and return the number of rows in each table."""
    pages = _read(processed / "pages.jsonl", Page)
    questions = _read(processed / "questions.jsonl", Question)
    labels = [
        label
        for split in STORED_LABELS
        for label in _read(processed / "labels" / f"{split}.jsonl", Label)
    ]
    # One transaction, so new pages can never stand next to old labels.
    with engine.begin() as connection:
        if connection.scalar(text("SELECT to_regclass('eval.label') IS NULL")):
            raise DatasetError(
                "The tables are missing. "
                "Create them with: uv run python scripts/database.py upgrade"
            )
        save_documents(connection, pages)
        save_questions(connection, questions, labels)
        return {
            table: connection.scalar(text(f"SELECT count(*) FROM {table}")) or 0  # noqa: S608
            for table in TABLES
        }


def _read[T](path: Path, kind: type[T]) -> list[T]:
    """Read one record per line, as scripts/dataset.py wrote them."""
    if not path.exists():
        raise DatasetError(
            f"{path.name} is missing. Create it with: uv run python scripts/dataset.py"
        )
    adapter = TypeAdapter(kind)
    records = []
    with path.open(encoding="utf-8") as file:
        for line in file:
            try:
                records.append(adapter.validate_json(line))
            except ValidationError:
                break
        else:
            return records
    # Raised outside the except block, because the original error quotes the record.
    raise DatasetError(
        f"{path.name}, line {len(records) + 1} is damaged. "
        "Write the files again with: uv run python scripts/dataset.py"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Set up the project's database.")
    parser.add_argument("command", choices=["upgrade", "load", "rollback"])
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
        if arguments.command == "load":
            print(f"Loading {PROCESSED} into {settings.db_name}", flush=True)
            for table, count in load(engine, PROCESSED).items():
                print(f"  {table:<16}{count:>7} rows")
            return 0
        create_app_login(settings)
        upgrade(engine)
    except (SettingsError, DatasetError) as error:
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
