"""One entry point for every way of searching."""

import threading
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from sqlalchemy import Engine, select

from app.documents.tables import evidence_unit
from app.llm.gateway import Budget, CallRecord, ModelUnavailable
from app.retrieval.index import Embedder
from app.retrieval.keyword import KeywordIndex, Scope, fingerprint
from app.retrieval.semantic import nearest

Method = Literal["keyword", "semantic"]


class ModelNotConfigured(Exception):
    """Meaning search needs an API key."""


@dataclass(frozen=True)
class Hit:
    unit_id: str
    document_id: str
    kind: Literal["text", "table_row"]
    text: str  # the original, not the text that was searched
    score: float  # only comparable within one method


@dataclass(frozen=True)
class SearchResult:
    hits: tuple[Hit, ...]
    call: CallRecord | None  # None if no model was asked


class Searcher:
    def __init__(self, engine: Engine, embedder: Embedder | None, budget_usd: Decimal) -> None:
        self._engine = engine
        self._embedder = embedder
        self._budget_usd = budget_usd
        self._keyword: tuple[tuple[int, ...], KeywordIndex] | None = None
        self._building = threading.Lock()

    def search(
        self,
        question: str,
        method: Method,
        scope: Scope,
        limit: int,
        budget: Budget | None = None,
    ) -> SearchResult:
        """Raises ModelNotConfigured, IndexNotReady, BudgetExceeded or ModelUnavailable."""
        if method == "keyword":
            return SearchResult(self._load(self._by_words(question, scope, limit)), None)
        if self._embedder is None:
            raise ModelNotConfigured
        embedded = self._embedder.embed([question], budget or Budget(self._budget_usd))
        if embedded.vectors is None:
            raise ModelUnavailable(embedded.record)
        model = self._embedder.embedding_model
        with self._engine.connect() as connection:
            found = nearest(connection, embedded.vectors[0], model, scope, limit)
        return SearchResult(self._load(found), embedded.record)

    def _by_words(self, question: str, scope: Scope, limit: int) -> list[tuple[str, float]]:
        with self._building, self._engine.connect() as connection:
            now = fingerprint(connection)
            if self._keyword is None or self._keyword[0] != now:
                self._keyword = (now, KeywordIndex(connection))
            index = self._keyword[1]
        return index.search(question, scope, limit)

    def _load(self, found: list[tuple[str, float]]) -> tuple[Hit, ...]:
        query = select(
            evidence_unit.c.id,
            evidence_unit.c.document_id,
            evidence_unit.c.kind,
            evidence_unit.c.text,
        ).where(evidence_unit.c.id.in_([unit_id for unit_id, _ in found]))
        with self._engine.connect() as connection:
            units = {row[0]: row for row in connection.execute(query)}
        return tuple(Hit(*units[key], score=score) for key, score in found if key in units)
