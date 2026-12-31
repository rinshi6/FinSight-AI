"""Embeds every search text that has no embedding yet, and pays for each text once."""

from collections.abc import Callable, Iterable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from sqlalchemy import Connection, Engine, exists, select
from sqlalchemy.dialects.postgresql import insert

from app.documents.tables import evidence_unit
from app.ingestion.finqa import DatasetError
from app.llm.gateway import Budget, Embedded
from app.retrieval.tables import embedding
from app.workflow.store import save_call

# Limits of one request: 2,048 texts and 300,000 tokens. A token is at least one byte.
MAX_TEXTS = 2048
MAX_BYTES = 300_000
PARALLEL = 4


class Embedder(Protocol):
    """What the index and the search need from the gateway."""

    @property
    def embedding_model(self) -> str: ...

    def embed(self, texts: Sequence[str], budget: Budget, *, keep: bool = True) -> Embedded: ...


@dataclass(frozen=True)
class Built:
    texts: int  # that had no embedding
    failed: int  # of these, still without one
    cost_usd: Decimal


def missing_texts(connection: Connection, model: str) -> list[tuple[str, str]]:
    """The hash and text of everything that still has to be embedded, each once."""
    old = select(evidence_unit.c.id).where(evidence_unit.c.content_hash.is_(None)).limit(1)
    if connection.execute(old).first():
        raise DatasetError(
            "Some evidence has no search text yet. "
            "Load it again with: uv run python scripts/database.py load"
        )
    done = exists().where(
        embedding.c.content_hash == evidence_unit.c.content_hash, embedding.c.model == model
    )
    query = select(evidence_unit.c.content_hash, evidence_unit.c.search_text).where(~done)
    return [
        (row[0], row[1]) for row in connection.execute(query.distinct().order_by("content_hash"))
    ]


def batches(texts: Iterable[tuple[str, str]]) -> Iterator[list[tuple[str, str]]]:
    batch: list[tuple[str, str]] = []
    size = 0
    for item in texts:
        length = len(item[1].encode())
        if batch and (len(batch) == MAX_TEXTS or size + length > MAX_BYTES):
            yield batch
            batch, size = [], 0
        batch.append(item)
        size += length
    if batch:
        yield batch


def build(
    engine: Engine,
    embedder: Embedder,
    budget: Budget,
    progress: Callable[[int], None] = lambda _: None,
) -> Built:
    """Each batch is saved at once, so an interrupted build continues where it stopped."""
    with engine.connect() as connection:
        texts = missing_texts(connection, embedder.embedding_model)

    def run(batch: list[tuple[str, str]]) -> tuple[int, Decimal]:
        found = embedder.embed([text for _, text in batch], budget, keep=False)
        with engine.begin() as connection:
            save_call(connection, found.record)
            if found.vectors is not None:
                rows = [
                    {"content_hash": key, "model": embedder.embedding_model, "vector": vector}
                    for (key, _), vector in zip(batch, found.vectors, strict=True)
                ]
                connection.execute(insert(embedding).on_conflict_do_nothing(), rows)
        progress(len(batch))
        return 0 if found.vectors is not None else len(batch), found.record.cost_usd

    with ThreadPoolExecutor(PARALLEL) as pool:
        results = list(pool.map(run, batches(texts)))
    return Built(
        texts=len(texts),
        failed=sum(failed for failed, _ in results),
        cost_usd=sum((cost for _, cost in results), Decimal(0)),
    )
