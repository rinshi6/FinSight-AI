"""A question can come without a document, because the system can search for the pages."""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    op.alter_column("query", "document_id", nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM query WHERE document_id IS NULL")
    op.alter_column("query", "document_id", nullable=False)
