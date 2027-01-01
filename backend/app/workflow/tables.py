"""What was asked, what was answered, and what each model call cost.

The API may add rows and never read them. "run" belongs to the experiments.
"""

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    Table,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.core.database import CONSTRAINT_NAMES, ID

metadata = MetaData(naming_convention=CONSTRAINT_NAMES)

run = Table(
    "run",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("config", JSONB, nullable=False),
    Column("git_commit", Text, nullable=False),
    Column("dataset_checksum", Text, nullable=False),
    Column("started_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
)

query = Table(
    "query",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("run_id", Uuid, ForeignKey("run.id", ondelete="CASCADE")),  # empty for a person
    Column("question", Text, nullable=False),
    # Not a foreign key, because loading the dataset replaces the documents.
    Column("document_id", ID),  # empty if the system searched for the pages
    Column("status", Text, nullable=False),
    # JSON and not JSONB, which refuses characters that a model can send.
    Column("answer", JSON(none_as_null=True)),
    Column("latency_ms", Integer, nullable=False),
    Column("cost_usd", Numeric, nullable=False),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    CheckConstraint("status IN ('answered', 'abstained', 'failed')", name="known_status"),
    Index("ix_query_run_id_status", "run_id", "status"),
)

llm_call = Table(
    "llm_call",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("query_id", Uuid, ForeignKey("query.id", ondelete="CASCADE")),  # empty for a search
    Column("model", Text, nullable=False),
    Column("prompt_version", Text, nullable=False),
    Column("outcome", Text, nullable=False),
    Column("attempts", Integer, nullable=False),
    Column("from_cache", Boolean, nullable=False),
    Column("input_tokens", Integer, nullable=False),
    Column("cached_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("reasoning_tokens", Integer, nullable=False),
    Column("cost_usd", Numeric, nullable=False),
    Column("latency_ms", Integer, nullable=False),
    Column("error", Text),
    Column("response", JSON(none_as_null=True)),
    Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Index("ix_llm_call_query_id", "query_id"),
)
