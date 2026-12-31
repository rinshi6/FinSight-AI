"""Meaning search: the units whose embedding points in the direction of the question's."""

from collections.abc import Sequence

from sqlalchemy import Connection, and_, select

from app.documents.tables import document, evidence_unit
from app.retrieval.keyword import IndexNotReady, Scope
from app.retrieval.tables import embedding


def nearest(
    connection: Connection, vector: Sequence[float], model: str, scope: Scope, limit: int
) -> list[tuple[str, float]]:
    """The IDs with their similarity, from 1 for the same direction down to -1.

    This compares with every unit in scope. An approximate index could miss the best one, and
    all 81,000 take 0.25 seconds at the median (evaluation/results/retrieval/).
    """
    distance = embedding.c.vector.cosine_distance(list(vector))
    query = (
        select(evidence_unit.c.id, distance)
        .join(document)
        .outerjoin(
            embedding,
            and_(
                embedding.c.content_hash == evidence_unit.c.content_hash,
                embedding.c.model == model,
            ),
        )
        # A unit without an embedding comes first, so an incomplete index cannot go unnoticed.
        .order_by(distance.nulls_first(), document.c.id, evidence_unit.c.position)
        .limit(limit)
    )
    if scope.document_id is not None:
        query = query.where(document.c.id == scope.document_id)
    if scope.ticker is not None:
        query = query.where(document.c.ticker == scope.ticker)
    if scope.fiscal_year is not None:
        query = query.where(document.c.fiscal_year == scope.fiscal_year)
    rows = connection.execute(query).all()
    if rows and rows[0][1] is None:
        raise IndexNotReady
    return [(row[0], 1 - row[1]) for row in rows]
