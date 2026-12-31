"""The tables that the application may read: documents and their evidence."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    SmallInteger,
    Table,
    Text,
    UniqueConstraint,
)

from app.core.database import CONSTRAINT_NAMES, ID

metadata = MetaData(naming_convention=CONSTRAINT_NAMES)

document = Table(
    "document",
    metadata,
    Column("id", ID, primary_key=True),
    Column("source", Text, nullable=False),
    Column("ticker", Text, nullable=False),
    Column("fiscal_year", SmallInteger, nullable=False),  # the year in FinQA's ID
    Column("page", Integer, nullable=False),
    Index("ix_document_ticker_fiscal_year", "ticker", "fiscal_year"),
)

evidence_unit = Table(
    "evidence_unit",
    metadata,
    Column("id", ID, primary_key=True),
    Column("document_id", ID, ForeignKey("document.id", ondelete="CASCADE"), nullable=False),
    Column("position", SmallInteger, nullable=False),  # by ID, table_10 would precede table_2
    Column("kind", Text, nullable=False),
    Column("text", Text, nullable=False),
    # Only for finding the unit. Empty in rows from before Phase 7, until they are loaded again.
    Column("search_text", Text),
    Column("content_hash", ID),
    UniqueConstraint("document_id", "position"),
    CheckConstraint("kind IN ('text', 'table_row')", name="known_kind"),
    Index("ix_evidence_unit_content_hash", "content_hash"),
)

table_cell = Table(
    "table_cell",
    metadata,
    Column("id", ID, primary_key=True),
    Column(
        "evidence_unit_id", ID, ForeignKey("evidence_unit.id", ondelete="CASCADE"), nullable=False
    ),
    Column("position", SmallInteger, nullable=False),
    Column("row_label", Text, nullable=False),
    Column("column_label", Text, nullable=False),
    Column("raw", Text, nullable=False),
    Column("value", Numeric),  # exact, and percentages are fractions
    Column("is_percent", Boolean),
    Column("currency", Text),
    Column("unit_multiplier", Numeric),
    Column("unit_source", ID),
    Column("no_value_reason", Text),
    UniqueConstraint("evidence_unit_id", "position"),
    # Missing means missing, with a reason (constitution, rule 6).
    CheckConstraint("(value IS NULL) <> (no_value_reason IS NULL)", name="value_or_reason"),
    CheckConstraint(
        "(value IS NULL) = (is_percent IS NULL) "
        "AND (value IS NOT NULL OR (currency IS NULL AND unit_multiplier IS NULL))",
        name="value_has_details",
    ),
    # Every scale can be traced (constitution, rule 3).
    CheckConstraint("(unit_multiplier IS NULL) = (unit_source IS NULL)", name="scale_has_source"),
)
