"""Create the documents that the API reads, and the labels that it may not.

A migration describes one moment in time. It does not use the table descriptions of the
application, because those will change later and this step must not.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None

ID = sa.Text(collation="C")
CREATE_LARGE_OBJECT = "lo_creat(integer), lo_create(oid), lo_from_bytea(oid, bytea)"


def for_this_database(statement: str) -> str:
    """Fill in the database's name, which differs between tests and real use."""
    return f"DO $$ BEGIN EXECUTE format('{statement}', current_database()); END $$"


def upgrade() -> None:
    op.create_table(
        "document",
        sa.Column("id", ID, nullable=False),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("ticker", sa.Text, nullable=False),
        sa.Column("fiscal_year", sa.SmallInteger, nullable=False),
        sa.Column("page", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_document"),
    )
    op.create_index("ix_document_ticker_fiscal_year", "document", ["ticker", "fiscal_year"])
    op.create_table(
        "evidence_unit",
        sa.Column("id", ID, nullable=False),
        sa.Column("document_id", ID, nullable=False),
        sa.Column("position", sa.SmallInteger, nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_evidence_unit"),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["document.id"],
            name="fk_evidence_unit_document_id",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "document_id", "position", name="uq_evidence_unit_document_id_position"
        ),
        sa.CheckConstraint("kind IN ('text', 'table_row')", name="ck_evidence_unit_known_kind"),
    )
    op.create_table(
        "table_cell",
        sa.Column("id", ID, nullable=False),
        sa.Column("evidence_unit_id", ID, nullable=False),
        sa.Column("position", sa.SmallInteger, nullable=False),
        sa.Column("row_label", sa.Text, nullable=False),
        sa.Column("column_label", sa.Text, nullable=False),
        sa.Column("raw", sa.Text, nullable=False),
        sa.Column("value", sa.Numeric),
        sa.Column("is_percent", sa.Boolean),
        sa.Column("currency", sa.Text),
        sa.Column("unit_multiplier", sa.Numeric),
        sa.Column("unit_source", ID),
        sa.Column("no_value_reason", sa.Text),
        sa.PrimaryKeyConstraint("id", name="pk_table_cell"),
        sa.ForeignKeyConstraint(
            ["evidence_unit_id"],
            ["evidence_unit.id"],
            name="fk_table_cell_evidence_unit_id",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "evidence_unit_id", "position", name="uq_table_cell_evidence_unit_id_position"
        ),
        sa.CheckConstraint(
            "(value IS NULL) <> (no_value_reason IS NULL)", name="ck_table_cell_value_or_reason"
        ),
        sa.CheckConstraint(
            "(value IS NULL) = (is_percent IS NULL) "
            "AND (value IS NOT NULL OR (currency IS NULL AND unit_multiplier IS NULL))",
            name="ck_table_cell_value_has_details",
        ),
        sa.CheckConstraint(
            "(unit_multiplier IS NULL) = (unit_source IS NULL)",
            name="ck_table_cell_scale_has_source",
        ),
    )

    op.execute("CREATE SCHEMA eval")
    op.create_table(
        "question",
        sa.Column("key", ID, nullable=False),
        sa.Column("split", sa.Text, nullable=False),
        sa.Column("document_id", ID, nullable=False),
        sa.Column("question", sa.Text, nullable=False),
        sa.PrimaryKeyConstraint("key", name="pk_question"),
        schema="eval",
    )
    op.create_table(
        "label",
        sa.Column("question_key", ID, nullable=False),
        sa.Column("program", sa.Text, nullable=False),
        sa.Column("exe_ans", JSONB, nullable=False),
        sa.Column("gold_inds", JSONB, nullable=False),
        sa.Column("answer", sa.Text, nullable=False),
        sa.PrimaryKeyConstraint("question_key", name="pk_label"),
        sa.ForeignKeyConstraint(
            ["question_key"],
            ["eval.question.key"],
            name="fk_label_question_key",
            ondelete="CASCADE",
        ),
        schema="eval",
    )

    # A login has no rights until someone grants them, so eval needs no line here.
    op.execute("GRANT SELECT ON document, evidence_unit, table_cell TO finsight_app")
    # The exceptions: PostgreSQL lets every login create temporary tables and large objects.
    op.execute(for_this_database("REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC"))
    op.execute(f"REVOKE EXECUTE ON FUNCTION {CREATE_LARGE_OBJECT} FROM PUBLIC")


def downgrade() -> None:
    op.execute(for_this_database("GRANT TEMPORARY ON DATABASE %I TO PUBLIC"))
    op.execute(f"GRANT EXECUTE ON FUNCTION {CREATE_LARGE_OBJECT} TO PUBLIC")
    op.drop_table("label", schema="eval")
    op.drop_table("question", schema="eval")
    op.execute("DROP SCHEMA eval")  # fails if it holds anything that we did not create
    op.drop_table("table_cell")
    op.drop_table("evidence_unit")
    op.drop_table("document")
