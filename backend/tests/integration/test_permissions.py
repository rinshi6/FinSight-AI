"""The API's login reads documents, adds records, and cannot reach the labels."""

import pytest
from app.core.database import APP_LOGIN
from database import rollback, upgrade
from sqlalchemy import Engine, text
from sqlalchemy.exc import ProgrammingError

pytestmark = pytest.mark.integration

PERMISSION_DENIED = "42501"  # PostgreSQL's own code, so a missing table cannot pass as refused

# Every column outside eval. A new one must be added here on purpose.
READABLE = ("document", "evidence_unit", "table_cell", "embedding")
INSERTABLE = ("query", "llm_call")
PUBLIC_COLUMNS = {
    "document": {"id", "source", "ticker", "fiscal_year", "page"},
    "evidence_unit": {
        "id",
        "document_id",
        "position",
        "kind",
        "text",
        "search_text",
        "content_hash",
    },
    "embedding": {"content_hash", "model", "vector"},
    "table_cell": {
        "id",
        "evidence_unit_id",
        "position",
        "row_label",
        "column_label",
        "raw",
        "value",
        "is_percent",
        "currency",
        "unit_multiplier",
        "unit_source",
        "no_value_reason",
    },
    "run": {"id", "config", "git_commit", "dataset_checksum", "started_at"},
    "query": {
        "id",
        "run_id",
        "question",
        "document_id",
        "status",
        "answer",
        "latency_ms",
        "cost_usd",
        "created_at",
    },
    "llm_call": {
        "id",
        "query_id",
        "model",
        "prompt_version",
        "outcome",
        "attempts",
        "from_cache",
        "input_tokens",
        "cached_tokens",
        "output_tokens",
        "reasoning_tokens",
        "cost_usd",
        "latency_ms",
        "error",
        "response",
        "created_at",
    },
}
QUERY = "00000000-0000-0000-0000-000000000001"

ROWS = [
    "INSERT INTO document VALUES ('A/2020/page_1.pdf', 'test', 'A', 2020, 1)",
    "INSERT INTO eval.question VALUES ('dev:q', 'dev', 'A/2020/page_1.pdf', 'How much?')",
    "INSERT INTO eval.label VALUES ('dev:q', 'add(1, 2)', '3', '{}', '3')",
    f"INSERT INTO query VALUES ('{QUERY}', NULL, 'How much?', 'A', 'answered', '{{}}', 1, 0)",  # noqa: S608
    f"INSERT INTO eval.result VALUES ('{QUERY}', 'dev:q', '3', 'correct')",  # noqa: S608
]


@pytest.fixture(scope="module", autouse=True)
def rows(database: Engine) -> None:
    with database.begin() as connection:
        for row in ROWS:
            connection.execute(text(row))


def refusal(engine: Engine, sql: str) -> str | None:
    """Try a statement and return PostgreSQL's error code. Nothing is kept."""
    with engine.connect() as connection:
        try:
            connection.execute(text(sql))
        except ProgrammingError as error:
            return getattr(error.orig, "sqlstate", None)
    return None


def test_owner_can_read_every_eval_table_and_the_api_none(
    database: Engine, app_engine: Engine
) -> None:
    with database.connect() as connection:
        tables = connection.scalars(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'eval'")
        ).all()
        for table in tables:
            # Without a row here, "refused" and "empty" could be confused. Add one to ROWS.
            assert connection.execute(text(f'SELECT * FROM eval."{table}"')).first(), table  # noqa: S608

    assert {"question", "label"} <= set(tables)
    for table in tables:
        assert refusal(app_engine, f'SELECT * FROM eval."{table}"') == PERMISSION_DENIED, table  # noqa: S608


def test_api_has_exactly_these_rights_on_all_tables(database: Engine) -> None:
    query = text(
        "SELECT n.nspname || '.' || c.relname, p.name "
        "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "CROSS JOIN unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'REFERENCES']) AS p(name) "
        "WHERE n.nspname IN ('public', 'eval') AND c.relkind IN ('r', 'p', 'v', 'm', 'f') "
        "AND has_any_column_privilege(:login, c.oid, p.name)"
    )
    with database.connect() as connection:
        rights = {tuple(row) for row in connection.execute(query, {"login": APP_LOGIN})}

    assert rights == {(f"public.{table}", "SELECT") for table in READABLE} | {
        (f"public.{table}", "INSERT") for table in INSERTABLE
    }


def test_api_can_add_a_record_but_not_read_or_change_it(app_engine: Engine) -> None:
    row = "(gen_random_uuid(), NULL, 'How much?', 'A', 'answered', '{}', 1, 0)"
    assert refusal(app_engine, f"INSERT INTO query VALUES {row}") is None  # noqa: S608

    for sql in ("SELECT * FROM query", "UPDATE query SET cost_usd = 0", "DELETE FROM llm_call"):
        assert refusal(app_engine, sql) == PERMISSION_DENIED, sql


def test_api_can_read_documents(app_engine: Engine) -> None:
    with app_engine.connect() as connection:
        assert connection.scalar(text("SELECT id FROM document")) == "A/2020/page_1.pdf"


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO document VALUES ('B', 'test', 'B', 2020, 1)",
        "UPDATE document SET page = 2",
        "DELETE FROM document",
        "TRUNCATE document CASCADE",
        "DROP TABLE document CASCADE",
        "ALTER TABLE document ADD COLUMN extra integer",
        "INSERT INTO run VALUES (gen_random_uuid(), '{}', 'x', 'x')",
        "CREATE TABLE mine (id integer)",
        "CREATE TABLE eval.mine (id integer)",
        "CREATE TEMPORARY TABLE mine (id integer)",
        "CREATE SCHEMA mine",
        "SELECT lo_creat(-1)",
        "SELECT lo_create(0)",
        "SELECT lo_from_bytea(0, 'x')",
        "CREATE ROLE mine",
        "CREATE EXTENSION hstore",
        "GRANT USAGE ON SCHEMA eval TO finsight_app",
        "ALTER ROLE finsight_app SUPERUSER",
    ],
)
def test_api_cannot_change_or_create_anything(app_engine: Engine, sql: str) -> None:
    assert refusal(app_engine, sql) == PERMISSION_DENIED


def test_api_login_belongs_to_no_other_role(database: Engine) -> None:
    query = text(
        "SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.member "
        "WHERE r.rolname = :login"
    )
    with database.connect() as connection:
        assert connection.scalar(query, {"login": APP_LOGIN}) == 0


def test_public_tables_hold_only_allowed_columns(database: Engine) -> None:
    query = text(
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name <> 'alembic_version'"
    )
    with database.connect() as connection:
        found = {tuple(row) for row in connection.execute(query)}

    assert found == {(table, name) for table, names in PUBLIC_COLUMNS.items() for name in names}


def test_rollback_restores_the_rights_that_were_taken_away(empty_database: Engine) -> None:
    query = text(
        "SELECT has_database_privilege(:login, current_database(), 'TEMPORARY'), "
        "has_function_privilege(:login, 'lo_create(oid)', 'EXECUTE')"
    )

    def allowed() -> object:
        with empty_database.connect() as connection:
            return tuple(connection.execute(query, {"login": APP_LOGIN}).one())

    before = allowed()
    upgrade(empty_database)
    during = allowed()
    rollback(empty_database)

    assert (before, during, allowed()) == ((True, True), (False, False), (True, True))
