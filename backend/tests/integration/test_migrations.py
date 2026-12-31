"""The database structure can be built, removed and built again, and matches the code (AC-1)."""

import pytest
from alembic import command
from alembic.util import CommandError
from app.documents.tables import metadata as documents
from app.evaluation.tables import metadata as evaluation
from app.retrieval.tables import metadata as retrieval
from app.workflow.tables import metadata as workflow
from database import migrate, rollback, upgrade
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

pytestmark = pytest.mark.integration

TABLES = {
    "public.document",
    "public.evidence_unit",
    "public.table_cell",
    "public.run",
    "public.query",
    "public.llm_call",
    "public.embedding",
    "eval.question",
    "eval.label",
    "eval.result",
}
BOOKKEEPING = "public.alembic_version"  # Alembic's own table


def tables(engine: Engine) -> set[str]:
    query = text(
        "SELECT schemaname || '.' || tablename FROM pg_tables "
        "WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
    )
    with engine.connect() as connection:
        return set(connection.scalars(query))


def run(engine: Engine, sql: str) -> None:
    with engine.begin() as connection:
        connection.execute(text(sql))


def test_structure_goes_up_down_and_up_again(empty_database: Engine) -> None:
    assert tables(empty_database) == set()

    upgrade(empty_database)
    assert tables(empty_database) == TABLES | {BOOKKEEPING}

    rollback(empty_database)
    assert tables(empty_database) == {BOOKKEEPING}
    with empty_database.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM alembic_version")) == 0
        assert not connection.scalar(text("SELECT to_regnamespace('eval') IS NOT NULL"))

    upgrade(empty_database)
    assert tables(empty_database) == TABLES | {BOOKKEEPING}


def test_upgrading_twice_does_no_harm(empty_database: Engine) -> None:
    upgrade(empty_database)
    run(empty_database, "INSERT INTO document VALUES ('A/2020/page_1.pdf', 'test', 'A', 2020, 1)")

    upgrade(empty_database)

    with empty_database.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM document")) == 1


def test_code_and_database_describe_the_same_tables(empty_database: Engine) -> None:
    upgrade(empty_database)

    migrate(empty_database, command.check)  # raises if they differ


@pytest.mark.parametrize("table", ["document", "eval.label"])
def test_a_difference_would_be_noticed(empty_database: Engine, table: str) -> None:
    upgrade(empty_database)
    run(empty_database, f"ALTER TABLE {table} ADD COLUMN extra integer")

    with pytest.raises(CommandError, match="extra"):
        migrate(empty_database, command.check)


def rules(engine: Engine) -> list[tuple[str, ...]]:
    """What Alembic's comparison leaves out: CHECK rules, and how text is sorted."""
    checks = text(
        "SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid) "
        "FROM pg_constraint WHERE contype = 'c' AND conrelid <> 0 ORDER BY 1, 2"
    )
    sorting = text(
        "SELECT table_schema, table_name, column_name, collation_name "
        "FROM information_schema.columns "
        "WHERE collation_name IS NOT NULL AND table_schema IN ('public', 'eval') "
        "AND table_name <> 'alembic_version' ORDER BY 1, 2, 3"
    )
    with engine.connect() as connection:
        return [
            tuple(map(str, row)) for query in (checks, sorting) for row in connection.execute(query)
        ]


def test_code_and_database_have_the_same_rules(empty_database: Engine) -> None:
    upgrade(empty_database)
    from_migration = rules(empty_database)
    rollback(empty_database)

    run(empty_database, "CREATE SCHEMA eval")
    documents.create_all(empty_database)
    workflow.create_all(empty_database)
    run(empty_database, "CREATE EXTENSION vector")
    retrieval.create_all(empty_database)
    evaluation.create_all(empty_database)

    assert len(from_migration) > 4
    assert rules(empty_database) == from_migration


GOOD_CELL = {
    "value": "15.2",
    "is_percent": "false",
    "unit_multiplier": "1000000",
    "unit_source": "'A/2020/page_1.pdf#table_0'",
    "no_value_reason": "NULL",
}


@pytest.mark.parametrize(
    ("change", "broken_rule"),
    [
        ({}, None),
        ({"no_value_reason": "'dash'"}, "value_or_reason"),
        (
            {
                "value": "NULL",
                "is_percent": "NULL",
                "unit_multiplier": "NULL",
                "unit_source": "NULL",
            },
            "value_or_reason",
        ),
        ({"is_percent": "NULL"}, "value_has_details"),
        ({"value": "NULL", "no_value_reason": "'dash'"}, "value_has_details"),
        ({"unit_source": "NULL"}, "scale_has_source"),
    ],
)
def test_database_rejects_an_unexplained_cell(
    empty_database: Engine, change: dict[str, str], broken_rule: str | None
) -> None:
    """A missing value has a reason, and a scale has a source (constitution, rules 3 and 6)."""
    upgrade(empty_database)
    cell = GOOD_CELL | change
    page = "INSERT INTO document VALUES ('A/2020/page_1.pdf', 'test', 'A', 2020, 1)"
    row = "INSERT INTO evidence_unit VALUES ('u', 'A/2020/page_1.pdf', 0, 'table_row', 'x')"
    run(empty_database, page)
    run(empty_database, row)
    insert = (
        "INSERT INTO table_cell "  # noqa: S608 - fixed values from this file
        "(id, evidence_unit_id, position, row_label, column_label, raw, "
        f"{', '.join(cell)}) VALUES ('c', 'u', 0, '', '', '15.2', {', '.join(cell.values())})"
    )

    if broken_rule is None:
        run(empty_database, insert)
    else:
        with pytest.raises(IntegrityError, match=broken_rule):
            run(empty_database, insert)
