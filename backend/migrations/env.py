"""Alembic runs this file for every command. scripts/database.py passes the connection."""

from alembic import context
from app.documents.tables import metadata as documents
from app.evaluation.tables import metadata as evaluation
from app.retrieval.tables import metadata as retrieval
from app.workflow.tables import metadata as workflow

context.configure(
    connection=context.config.attributes["connection"],
    target_metadata=[documents, workflow, retrieval, evaluation],
    include_schemas=True,  # compare the eval schema too, not only public
)
with context.begin_transaction():
    context.run_migrations()
