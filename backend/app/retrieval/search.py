"""One entry point for every way of searching."""

import threading
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, Protocol

from sqlalchemy import Engine, select

from app.documents.tables import evidence_unit
from app.llm.gateway import Budget, CallRecord, ModelUnavailable
from app.retrieval.fusion import fuse
from app.retrieval.index import Embedder
from app.retrieval.keyword import KeywordIndex, Scope, fingerprint
from app.retrieval.semantic import nearest

Method = Literal["keyword", "semantic", "hybrid", "reranked"]
DEFAULT_METHOD: Method = "reranked"  # chosen on dev, see decision 20
DEPTH = 100  # places of each ranking that are combined, which covers every whole page
CANDIDATES = 30  # read by the reranker


class ModelNotConfigured(Exception):
    """Meaning search needs an API key."""


class Scorer(Protocol):
    def scores(self, question: str, texts: Sequence[str]) -> list[float]: ...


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
    def __init__(
        self,
        engine: Engine,
        embedder: Embedder | None,
        budget_usd: Decimal,
        reranker: Scorer,
    ) -> None:
        self._engine = engine
        self._embedder = embedder
        self._budget_usd = budget_usd
        self._reranker = reranker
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
        """Raises ModelNotConfigured, IndexNotReady, BudgetExceeded, ModelUnavailable or
        RerankerNotReady.
        """
        if method == "keyword":
            return SearchResult(self._load(self._by_words(question, scope, limit)), None)
        if self._embedder is None:
            raise ModelNotConfigured
        embedded = self._embedder.embed([question], budget or Budget(self._budget_usd))
        if embedded.vectors is None:
            raise ModelUnavailable(embedded.record)
        model = self._embedder.embedding_model
        depth = limit if method == "semantic" else DEPTH
        with self._engine.connect() as connection:
            found = nearest(connection, embedded.vectors[0], model, scope, depth)
        if method != "semantic":
            rankings = [_units(self._by_words(question, scope, DEPTH)), _units(found)]
            found = fuse(rankings)
            if method == "reranked":
                candidates = _units(found[:CANDIDATES])
                found = fuse([*rankings, self._by_reading(question, candidates)])
        return SearchResult(self._load(found[:limit]), embedded.record)

    def _by_reading(self, question: str, candidates: list[str]) -> list[str]:
        query = select(evidence_unit.c.id, evidence_unit.c.search_text).where(
            evidence_unit.c.id.in_(candidates)
        )
        with self._engine.connect() as connection:
            texts = {row[0]: row[1] or "" for row in connection.execute(query)}
        units = [unit for unit in candidates if unit in texts]
        scores = self._reranker.scores(question, [texts[unit] for unit in units])
        order = sorted(range(len(units)), key=lambda place: -scores[place])  # keeps ties in order
        return [units[place] for place in order]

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


def _units(found: list[tuple[str, float]]) -> list[str]:
    return [unit for unit, _ in found]
