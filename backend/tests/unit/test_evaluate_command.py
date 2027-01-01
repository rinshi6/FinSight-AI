"""The command that runs experiments: which questions, and what happens to a stored result."""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import evaluate
import pytest
from app.core.settings import Settings
from app.evaluation.experiment import Prediction
from app.evaluation.finqa_format import NO_PROGRAM
from app.evaluation.labels import Label
from app.evaluation.metrics import Category
from app.ingestion.finqa import DatasetError, FinQA, Question, RawPage
from app.llm.gateway import ModelUnavailable, Outcome
from plans import DOC, TABLE, record
from pydantic import SecretStr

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


def test_the_page_without_its_evidence_is_also_what_is_priced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    label = Label("dev:q", "add(1, 2)", 3.0, {"table_1": ""}, "")
    monkeypatch.setattr(evaluate, "labels_of", lambda _: {"dev:q": label})
    question = Question("dev:q", "dev", DOC, "?")
    finqa = FinQA({}, {DOC: RawPage(DOC, ("rent",), (), TABLE, TABLE)})
    sent: list[str] = []

    class Priced:
        def expected_cost(self, prompt: Any, message: str, *_: Any) -> Decimal:
            sent.append(message)
            return Decimal(1)

    for system in ("graph", "missing"):
        find = evaluate.Pages(finqa, system, {}).find
        evaluate.estimate(cast(Any, Priced()), system, [question], find)
    assert ["revenue" in message for message in sent] == [True, False]


def test_a_searching_system_reads_what_was_found_and_keeps_it() -> None:
    other = "OTHR/2023/page_1.pdf"
    raw = {each: RawPage(each, (), (), TABLE, TABLE) for each in (DOC, other)}
    question = Question("dev:q", "dev", DOC, "?")
    failed = record(Outcome.ERROR)
    ranked = {"dev:q": evaluate.Ranked((other, DOC), (record(),))}
    pages = evaluate.Pages(FinQA({}, raw), "plain-hybrid", ranked)

    assert list(pages.find(question).pages) == [other, DOC]
    assert pages.find(question).searched
    prediction = Prediction(question, None, (), (), 1)
    details = evaluate.describe_answers("plain-hybrid", [prediction], pages)
    assert details == {"dev:q": {"pages": (other, DOC), "program": NO_PROGRAM}}

    broken = evaluate.Pages(FinQA({}, raw), "search", {"dev:q": ModelUnavailable(failed)})
    with pytest.raises(ModelUnavailable):
        broken.find(question)


def test_each_searching_experiment_changes_one_thing() -> None:
    order = ["model-semantic", "model-hybrid", "plain-hybrid", "graph-hybrid", "search"]
    setups = [evaluate.SYSTEMS[name] for name in order]

    for before, now, name in zip(setups, setups[1:], order, strict=False):
        assert now.compared_with == name
        assert (now.search != before.search) + (now.plans != before.plans) == 1


def test_a_complete_test_run_is_never_repeated(tmp_path: Path) -> None:
    path = tmp_path / "run.json"
    evaluate.refuse_second_test(path)
    evaluate.store(path, *result("one", Category.WRONG, errors=1))
    evaluate.refuse_second_test(path)  # the missing reply may be asked for again
    evaluate.store(path, *result("two", Category.WRONG))

    with pytest.raises(DatasetError, match="done"):
        evaluate.refuse_second_test(path)


@pytest.mark.parametrize("amount", [["--final-test"], ["--questions", "883"]])
def test_a_full_run_needs_committed_code(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], amount: list[str]
) -> None:
    secret = SecretStr("x")
    settings = Settings(_env_file=None, db_app_password=secret, openai_api_key=secret)
    monkeypatch.setattr(evaluate, "configure_logging", lambda level: None)
    monkeypatch.setattr(evaluate, "load_settings", lambda: settings)
    monkeypatch.setattr(evaluate, "git", lambda *arguments: " M changed.py")
    monkeypatch.setattr(evaluate, "load_finqa", lambda folder: pytest.fail("it went on"))
    monkeypatch.setattr("sys.argv", ["evaluate.py", *amount])

    assert evaluate.main() == 1
    assert "Commit your changes first" in capsys.readouterr().err


def result(run_id: str, category: Category, errors: int = 0) -> tuple[Any, ...]:
    prediction = Prediction(QUESTIONS[0], Decimal("0.3"), ("table_1",), (), 1, warnings=("years",))
    match = {"correct": int(category is Category.CORRECT), "questions": 1}
    calls = {"outcomes": {"error": errors} if errors else {"ok": 1}, "not_made": 0}
    summary = {"run_id": run_id, "answer_match": match, "calls": calls}
    return summary, [prediction], {QUESTIONS[0].key: category}, {}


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
