"""Keyword search with BM25, in memory. A shared word counts more if it is rare."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

import bm25s
import numpy as np
from bm25s.stopwords import STOPWORDS_EN
from numpy.typing import NDArray
from sqlalchemy import Connection, select, text

from app.documents.tables import document, evidence_unit

WORD = re.compile(r"[a-z]+|\d+(?:[.,]\d+)*")
STOP_WORDS = frozenset(STOPWORDS_EN)


@dataclass(frozen=True)
class Scope:
    """Where to search. Everything that is None does not limit the search."""

    document_id: str | None = None
    ticker: str | None = None
    fiscal_year: int | None = None


class IndexNotReady(Exception):
    """Some evidence cannot be found yet, so a result would be incomplete."""


def words(text: str) -> list[str]:
    """No stemming: on train, it changed Recall@3 by less than one point."""
    return [word for word in WORD.findall(text.lower()) if word not in STOP_WORDS]


def fingerprint(connection: Connection) -> tuple[int, ...]:
    """Changes whenever documents are added, replaced or removed.

    xmin is the number of the transaction that wrote a row.
    """
    query = text("SELECT count(*), coalesce(sum(xmin::text::bigint), 0)::bigint FROM document")
    return tuple(connection.execute(query).one())


class KeywordIndex:
    def __init__(self, connection: Connection) -> None:
        rows = connection.execute(
            select(
                evidence_unit.c.id,
                evidence_unit.c.search_text,
                document.c.id,
                document.c.ticker,
                document.c.fiscal_year,
            )
            .join(document)
            .order_by(document.c.id, evidence_unit.c.position)
        ).all()
        if any(row[1] is None for row in rows):
            raise IndexNotReady
        self._ids: list[str] = [row[0] for row in rows]
        self._documents = np.array([row[2] for row in rows], dtype=object)
        self._tickers = np.array([row[3] for row in rows], dtype=object)
        self._years = np.array([row[4] for row in rows], dtype=np.int32)
        self._bm25 = bm25s.BM25()
        split = [words(row[1]) for row in rows]
        # A corpus without any word cannot be indexed, and nothing can be found in it.
        self._empty = not any(split)
        if not self._empty:
            self._bm25.index(split, show_progress=False)

    def search(self, question: str, scope: Scope, limit: int) -> list[tuple[str, float]]:
        """The IDs with their scores. Only units that share a word with the question."""
        asked = words(question)
        if self._empty or not asked:
            return []
        scores: NDArray[np.float32] = self._bm25.get_scores(asked)
        fits = scores > 0
        for values, wanted in (
            (self._documents, scope.document_id),
            (self._tickers, scope.ticker),
            (self._years, scope.fiscal_year),
        ):
            if wanted is not None:
                fits &= values == wanted
        found = np.flatnonzero(fits)
        # Stable, so equal scores stay in the order of documents and positions.
        best: Sequence[int] = found[np.argsort(-scores[found], kind="stable")][:limit].tolist()
        return [(self._ids[i], float(scores[i])) for i in best]
