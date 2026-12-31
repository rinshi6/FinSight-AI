"""Embeddings, stored by text and model. Loading the documents again leaves them alone."""

from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import Column, MetaData, Table, Text

from app.core.database import CONSTRAINT_NAMES, ID
from app.llm.gateway import DIMENSIONS

metadata = MetaData(naming_convention=CONSTRAINT_NAMES)

embedding = Table(
    "embedding",
    metadata,
    Column("content_hash", ID, primary_key=True),
    Column("model", Text, primary_key=True),
    Column("vector", HALFVEC(DIMENSIONS), nullable=False),  # 16 bits per number
)
