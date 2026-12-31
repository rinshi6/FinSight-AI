"""Saves the benchmark's questions and labels in the schema that the API cannot read."""

from collections.abc import Collection

from psycopg.types.json import Jsonb
from sqlalchemy import Connection, delete

from app.core.database import copy_rows
from app.evaluation.labels import Label
from app.evaluation.tables import label, question
from app.ingestion.finqa import DatasetError, Question

# Test labels wait for the final run. In the database, one forgotten filter would mix them
# into a tuning result (constitution, rule 9).
STORED_LABELS = ("train", "dev")


def save_questions(
    connection: Connection, questions: Collection[Question], labels: Collection[Label]
) -> None:
    """Replace all questions and labels. Nothing is final until the caller commits."""
    split_of = {found.key: found.split for found in questions}
    for found in labels:
        if found.key not in split_of:
            raise DatasetError(f"The label {found.key} has no question")
        if split_of[found.key] not in STORED_LABELS:
            raise DatasetError(f"{found.key} is not a train or dev label, so it is not stored")

    connection.execute(delete(question))  # and its label
    copy_rows(
        connection, question, [(q.key, q.split, q.document_id, q.question) for q in questions]
    )
    copy_rows(
        connection,
        label,
        [(x.key, x.program, Jsonb(x.exe_ans), Jsonb(x.gold_inds), x.answer) for x in labels],
    )
