"""The command that runs experiments: which questions, and what happens to a stored result."""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import evaluate
import pytest
from app.evaluation.experiment import Prediction
from app.evaluation.metrics import Category
from app.ingestion.finqa import Question

SAMPLE: list[str] = json.loads(evaluate.SAMPLE.read_text(encoding="utf-8"))
QUESTIONS = [Question(key, "dev", "D", "?") for key in SAMPLE] + [
    Question("dev:other", "dev", "D", "?"),
    Question("test:secret", "test", "D", "?"),
    Question("train:a", "train", "D", "?"),
]


def test_ten_come_from_the_hundred_and_all_means_dev() -> None:
    ten, hundred, everything = (
        [question.key for question in evaluate.choose(QUESTIONS, count)]
        for count in (10, 100, evaluate.ALL)
    )

    assert len(set(ten)) == 10
    assert set(ten) < set(hundred)
    assert hundred == SAMPLE
    assert everything == [*SAMPLE, "dev:other"]


def test_there_is_no_way_to_ask_for_test_questions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.argv", ["evaluate.py", "--questions", "10", "--split", "test"])
    with pytest.raises(SystemExit):
        evaluate.main()


def result(run_id: str, category: Category, errors: int = 0) -> tuple[Any, ...]:
    prediction = Prediction(QUESTIONS[0], Decimal("0.3"), ("table_1",), (), 1, warnings=("years",))
    match = {"correct": int(category is Category.CORRECT), "questions": 1}
    calls = {"outcomes": {"error": errors} if errors else {"ok": 1}, "not_made": 0}
    summary = {"run_id": run_id, "answer_match": match, "calls": calls}
    return summary, [prediction], {QUESTIONS[0].key: category}


def test_a_stored_result_is_compared_and_never_replaced(tmp_path: Path) -> None:
    path = tmp_path / "new" / "run.json"

    assert "Stored" in evaluate.store(path, *result("one", Category.CORRECT))
    [row] = path.with_suffix(".jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(row) == {
        "key": SAMPLE[0],
        "prediction": "0.3",
        "category": "correct",
        "sources": ["table_1"],
        "outcome": "not made",
        "warnings": ["years"],
    }

    assert "the same result" in evaluate.store(path, *result("two", Category.CORRECT))
    assert "1 questions differ" in evaluate.store(path, *result("three", Category.WRONG))
    assert json.loads(path.read_text(encoding="utf-8"))["run_id"] == "one"


def test_a_run_with_fewer_failed_calls_replaces_the_result_openly(tmp_path: Path) -> None:
    path = tmp_path / "run.json"
    evaluate.store(path, *result("one", Category.NO_ANSWER, errors=1))
    evaluate.store(path, *result("two", Category.CORRECT))

    stored = json.loads(path.read_text(encoding="utf-8"))
    assert (stored["run_id"], stored["replaces_run"]) == ("two", "one")
