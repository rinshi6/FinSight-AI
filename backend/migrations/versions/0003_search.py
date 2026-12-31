"""Add what search needs: a search text for each unit, and the embeddings."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import HALFVEC

revision = "0003"
down_revision = "0002"

ID = sa.Text(collation="C")


def upgrade() -> None:
    # Empty until the documents are loaded again, because Python works out the text.
    op.add_column("evidence_unit", sa.Column("search_text", sa.Text))
    op.add_column("evidence_unit", sa.Column("content_hash", ID))
    op.create_index("ix_evidence_unit_content_hash", "evidence_unit", ["content_hash"])

    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "embedding",
        sa.Column("content_hash", ID, nullable=False),
        sa.Column("model", sa.Text, nullable=False),
        sa.Column("vector", HALFVEC(1536), nullable=False),
        sa.PrimaryKeyConstraint("content_hash", "model", name="pk_embedding"),
    )
    # In the row itself. PostgreSQL would move such long values out, which slows every search.
    op.execute("ALTER TABLE embedding ALTER COLUMN vector SET STORAGE PLAIN")
    op.execute("GRANT SELECT ON embedding TO finsight_app")

    # A search or an index build calls a model without a question.
    op.alter_column("llm_call", "query_id", nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM llm_call WHERE query_id IS NULL")
    op.alter_column("llm_call", "query_id", nullable=False)
    op.drop_table("embedding")
    op.execute("DROP EXTENSION vector")
    op.drop_index("ix_evidence_unit_content_hash", "evidence_unit")
    op.drop_column("evidence_unit", "content_hash")
    op.drop_column("evidence_unit", "search_text")
