"""Meaning search: the units whose embedding points in the direction of the question's."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import Connection, Select, and_, select

from app.documents.tables import document, evidence_unit
from app.retrieval.keyword import IndexNotReady, Scope
from app.retrieval.tables import embedding


def nearest(
    connection: Connection, vector: Sequence[float], model: str, scope: Scope, limit: int
) -> list[tuple[str, float]]:
    """The IDs with their similarity, from 1 for the same direction down to -1.

    This compares with every unit in scope. An approximate index could miss the best one, and
    all 81,000 take about as long as the embedding call before it (decision 19).
    """
    rows = connection.execute(nearest_query(vector, model, scope, limit)).all()
    if rows and rows[0][1] is None:
        raise IndexNotReady
    return [(row[0], 1 - row[1]) for row in rows]


def nearest_query(
    vector: Sequence[float], model: str, scope: Scope, limit: int
) -> Select[str, Any]:
    distances = select(
        embedding.c.content_hash,
        embedding.c.vector.cosine_distance(list(vector)).label("distance"),
    ).where(embedding.c.model == model)
    # A page has about 29 vectors, so only those are read. For more pages, all distances are
    # calculated before the join. A join of the 3 KB vectors would go through shared memory,
    # and four such searches at once were enough to fill it.
    source = (
        distances.subquery("near")
        if scope.document_id is not None
        else distances.cte("near").prefix_with("MATERIALIZED", dialect="postgresql")
    )
    query = (
        select(evidence_unit.c.id, source.c.distance)
        .join(document)
        .outerjoin(source, and_(source.c.content_hash == evidence_unit.c.content_hash))
        # A unit without an embedding comes first, so an incomplete index cannot go unnoticed.
        .order_by(source.c.distance.nulls_first(), document.c.id, evidence_unit.c.position)
        .limit(limit)
    )
    if scope.document_id is not None:
        query = query.where(document.c.id == scope.document_id)
    if scope.ticker is not None:
        query = query.where(document.c.ticker == scope.ticker)
    if scope.fiscal_year is not None:
        query = query.where(document.c.fiscal_year == scope.fiscal_year)
    return query
