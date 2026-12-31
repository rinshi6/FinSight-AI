"""Create the records of questions, model calls and experiments."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002"
down_revision = "0001"

ID = sa.Text(collation="C")


def now(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "run",
        sa.Column("id", sa.Uuid, nullable=False),
        sa.Column("config", JSONB, nullable=False),
        sa.Column("git_commit", sa.Text, nullable=False),
        sa.Column("dataset_checksum", sa.Text, nullable=False),
        now("started_at"),
        sa.PrimaryKeyConstraint("id", name="pk_run"),
    )
    op.create_table(
        "query",
        sa.Column("id", sa.Uuid, nullable=False),
        sa.Column("run_id", sa.Uuid),
        sa.Column("question", sa.Text, nullable=False),
        sa.Column("document_id", ID, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("answer", sa.JSON),
        sa.Column("latency_ms", sa.Integer, nullable=False),
        sa.Column("cost_usd", sa.Numeric, nullable=False),
        now("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_query"),
        sa.ForeignKeyConstraint(["run_id"], ["run.id"], name="fk_query_run_id", ondelete="CASCADE"),
        sa.CheckConstraint(
            "status IN ('answered', 'abstained', 'failed')", name="ck_query_known_status"
        ),
    )
    op.create_index("ix_query_run_id_status", "query", ["run_id", "status"])
    op.create_table(
        "llm_call",
        sa.Column("id", sa.Uuid, nullable=False),
        sa.Column("query_id", sa.Uuid, nullable=False),
        sa.Column("model", sa.Text, nullable=False),
        sa.Column("prompt_version", sa.Text, nullable=False),
        sa.Column("outcome", sa.Text, nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("from_cache", sa.Boolean, nullable=False),
        sa.Column("input_tokens", sa.Integer, nullable=False),
        sa.Column("cached_tokens", sa.Integer, nullable=False),
        sa.Column("output_tokens", sa.Integer, nullable=False),
        sa.Column("reasoning_tokens", sa.Integer, nullable=False),
        sa.Column("cost_usd", sa.Numeric, nullable=False),
        sa.Column("latency_ms", sa.Integer, nullable=False),
        sa.Column("error", sa.Text),
        sa.Column("response", sa.JSON),
        now("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_llm_call"),
        sa.ForeignKeyConstraint(
            ["query_id"], ["query.id"], name="fk_llm_call_query_id", ondelete="CASCADE"
        ),
    )
    op.create_index("ix_llm_call_query_id", "llm_call", ["query_id"])
    op.create_table(
        "result",
        sa.Column("query_id", sa.Uuid, nullable=False),
        sa.Column("question_key", ID, nullable=False),
        sa.Column("prediction", JSONB),
        sa.Column("category", sa.Text, nullable=False),
        sa.PrimaryKeyConstraint("query_id", name="pk_result"),
        sa.ForeignKeyConstraint(
            ["query_id"], ["query.id"], name="fk_result_query_id", ondelete="CASCADE"
        ),
        schema="eval",
    )
    op.create_index("ix_result_category", "result", ["category"], schema="eval")

    # The API writes down what it did. Reading or changing the records is for the owner.
    op.execute("GRANT INSERT ON query, llm_call TO finsight_app")


def downgrade() -> None:
    op.drop_table("result", schema="eval")
    op.drop_table("llm_call")
    op.drop_table("query")
    op.drop_table("run")
