"""Writes down each question with its answer, its model calls and its price."""

import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import Connection, insert

from app.llm.gateway import CallRecord
from app.workflow.tables import llm_call, query

NOT_STORED = {"original_cost_usd", "original_latency_ms"}


def save_query(
    connection: Connection,
    *,
    question: str,
    document_id: str | None,
    status: Literal["answered", "abstained", "failed"],
    answer: dict[str, Any] | None,
    calls: Sequence[CallRecord],
    latency_ms: int,
    run_id: uuid.UUID | None = None,
    query_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Nothing is final until the caller commits. The IDs are made here, because the API's
    login may not read them back."""
    query_id = query_id or uuid.uuid4()
    connection.execute(
        insert(query).values(
            id=query_id,
            run_id=run_id,
            question=question,
            document_id=document_id,
            status=status,
            answer=answer,
            latency_ms=latency_ms,
            cost_usd=total_cost(calls),
        )
    )
    for call in calls:
        save_call(connection, call, query_id)
    return query_id


def save_call(connection: Connection, call: CallRecord, query_id: uuid.UUID | None = None) -> None:
    """A search or an index build calls a model without a question."""
    values = {name: value for name, value in vars(call).items() if name not in NOT_STORED}
    connection.execute(insert(llm_call).values(id=uuid.uuid4(), query_id=query_id, **values))


def total_cost(calls: Sequence[CallRecord]) -> Decimal:
    return sum((call.cost_usd for call in calls), Decimal(0))
