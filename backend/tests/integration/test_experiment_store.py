"""A run is stored with its settings, every question, every call and every result (AC-4)."""

from decimal import Decimal

import pytest
from app.evaluation.experiment import Prediction, save_run
from app.evaluation.metrics import Category
from app.ingestion.finqa import Question
from app.llm.gateway import CallRecord, Outcome
from sqlalchemy import Engine, text

pytestmark = pytest.mark.integration


def call(outcome: Outcome) -> CallRecord:
    price = Decimal("0.0003")
    return CallRecord("m", "p.v1", outcome, 1, False, 9, 0, 9, 0, price, price, 5, 5, response={})


def test_a_run_with_every_kind_of_prediction(database: Engine) -> None:
    given: dict[str, tuple[Decimal | bool | None, CallRecord | None, Category]] = {
        "dev:right": (Decimal("0.23577"), call(Outcome.OK), Category.CORRECT),
        "dev:yes": (True, call(Outcome.OK), Category.WRONG),
        "dev:abstained": (None, call(Outcome.OK), Category.NO_ANSWER),
        "dev:failed": (None, call(Outcome.ERROR), Category.NO_ANSWER),
        "dev:not_paid": (None, None, Category.NO_ANSWER),
    }
    predictions = [
        Prediction(
            Question(key, "dev", "D", "?"), value, ("text_1",), (record,) if record else (), 7
        )
        for key, (value, record, _) in given.items()
    ]
    with database.begin() as connection:
        run_id = save_run(
            connection,
            config={"model": "m"},
            git_commit="abc",
            dataset_checksum="123",
            predictions=predictions,
            categories={key: category for key, (_, _, category) in given.items()},
        )

    query = text(
        "SELECT r.question_key, r.prediction, r.category, q.status, count(c.id) "
        "FROM run JOIN query q ON q.run_id = run.id JOIN eval.result r ON r.query_id = q.id "
        "LEFT JOIN llm_call c ON c.query_id = q.id WHERE run.id = :id GROUP BY 1, 2, 3, 4"
    )
    with database.connect() as connection:
        rows = {row[0]: tuple(row[1:]) for row in connection.execute(query, {"id": run_id})}
        run = connection.execute(text("SELECT config, git_commit, dataset_checksum FROM run")).one()
    assert rows == {
        "dev:right": ("0.23577", "correct", "answered", 1),
        "dev:yes": ("yes", "wrong", "answered", 1),
        "dev:abstained": (None, "no answer", "abstained", 1),
        "dev:failed": (None, "no answer", "failed", 1),
        "dev:not_paid": (None, "no answer", "failed", 0),
    }
    assert tuple(run) == ({"model": "m"}, "abc", "123")
