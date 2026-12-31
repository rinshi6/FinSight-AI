"""The benchmark's questions and answers. The API's login has no rights on this schema."""

from sqlalchemy import Column, ForeignKey, MetaData, Table, Text
from sqlalchemy.dialects.postgresql import JSONB

from app.core.database import CONSTRAINT_NAMES, ID

metadata = MetaData(schema="eval", naming_convention=CONSTRAINT_NAMES)

question = Table(
    "question",
    metadata,
    Column("key", ID, primary_key=True),
    Column("split", Text, nullable=False),
    Column("document_id", ID, nullable=False),
    Column("question", Text, nullable=False),
)

label = Table(
    "label",
    metadata,
    Column(
        "question_key", ID, ForeignKey("eval.question.key", ondelete="CASCADE"), primary_key=True
    ),
    Column("program", Text, nullable=False),
    Column("exe_ans", JSONB, nullable=False),  # a number, or "yes" or "no"
    Column("gold_inds", JSONB, nullable=False),
    Column("answer", Text, nullable=False),
)
