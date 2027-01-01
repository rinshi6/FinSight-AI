"""The results in the repository: complete, and their totals follow from the predictions (AC-2)."""

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from app.evaluation.experiment import against
from app.evaluation.failures import Cause
from app.evaluation.metrics import Category

RESULTS = Path(__file__).resolve().parents[3] / "evaluation" / "results"
RUNS = [*sorted(RESULTS.glob("*.json")), *sorted(RESULTS.glob("test/*.json"))]
BASELINE = RESULTS / "baseline_answer.v1-gpt-6-luna-low-883.json"


def read(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    lines = path.with_suffix(".jsonl").read_text(encoding="utf-8").splitlines()
    return json.loads(path.read_text(encoding="utf-8")), [json.loads(line) for line in lines]


def test_experiment_1_covers_all_dev_questions() -> None:
    summary, predictions = read(BASELINE)

    assert len({row["key"] for row in predictions}) == len(predictions) == 883
    assert summary["answer_match"]["questions"] == 883
    assert "uncommitted" not in summary["git_commit"]


@pytest.mark.parametrize("path", RUNS, ids=lambda path: path.stem)
def test_totals_follow_from_the_predictions(path: Path) -> None:
    summary, predictions = read(path)
    counted = Counter(row["category"] for row in predictions)
    match = summary["answer_match"]

    assert {name: n for name, n in summary["categories"].items() if n} == counted
    assert (match["correct"], match["questions"]) == (counted["correct"], len(predictions))
    assert match["share"] == round(counted["correct"] / len(predictions), 4)
    assert all(row["key"].startswith(f"{summary['config']['split']}:") for row in predictions)
    for group in ("by_steps", "by_evidence"):
        for name in ("correct", "questions"):
            assert sum(row[name] for row in summary[group].values()) == match[name]


@pytest.mark.parametrize("path", RUNS, ids=lambda path: path.stem)
def test_official_scores_stand_apart_and_cover_every_question(path: Path) -> None:
    summary, predictions = read(path)
    if official := summary.get("official"):
        assert official.keys() == {"execution_accuracy", "program_accuracy"}
        assert all(row["program"][-1] == "EOF" for row in predictions)
        for each in official.values():
            assert each["share"] == round(each["correct"] / len(predictions), 4)


@pytest.mark.parametrize("path", RUNS, ids=lambda path: path.stem)
def test_a_result_names_what_produced_it(path: Path) -> None:
    summary, _ = read(path)

    assert {"run_id", "git_commit", "dataset_checksum", "config", "caveat"} <= summary.keys()
    assert {"model", "effort", "prompt_version", "usd_per_million_tokens", "finqa_commit"} <= (
        summary["config"].keys()
    )


def categories(system: str) -> dict[str, Category]:
    _, rows = read(RESULTS / f"{system}-gpt-6-luna-low-883.json")
    return {row["key"]: Category(row["category"]) for row in rows}


@pytest.mark.parametrize(
    ("system", "before"),
    [
        ("model-semantic.v4", "baseline_answer.v1"),
        ("model-hybrid.v4", "model-semantic.v4"),
        ("plain-hybrid.v4", "model-hybrid.v4"),
        ("graph-hybrid.v4", "plain-hybrid.v4"),
        ("search.v4", "graph-hybrid.v4"),
    ],
)
def test_each_experiment_is_compared_with_the_one_before(system: str, before: str) -> None:
    summary, _ = read(RESULTS / f"{system}-gpt-6-luna-low-883.json")
    stored = summary[f"minus_{before.partition('_')[0].partition('.')[0]}"]
    assert stored == against(categories(before), categories(system))


def test_only_the_steps_that_change_the_search_read_other_pages() -> None:
    semantic, hybrid, engine, second_plan, reranked = (
        [row["pages"] for row in read(RESULTS / f"{name}.v4-gpt-6-luna-low-883.json")[1]]
        for name in ("model-semantic", "model-hybrid", "plain-hybrid", "graph-hybrid", "search")
    )
    assert hybrid == engine == second_plan
    assert semantic != hybrid
    assert reranked != hybrid


@pytest.mark.parametrize("simpler", ["plain-hybrid.v4", "graph-hybrid.v4"])
def test_no_simpler_system_is_clearly_better_than_the_chosen_one(simpler: str) -> None:
    difference = against(categories("search.v4"), categories(simpler))
    assert not (difference["clear"] and difference["mean"] > 0)


def test_every_failure_of_the_chosen_system_has_one_cause_and_60_were_read() -> None:
    name = "search.v4-gpt-6-luna-low-883.jsonl"
    lines = (RESULTS.parent / "failures" / name).read_text(encoding="utf-8").splitlines()
    failures = [json.loads(line) for line in lines]
    _, rows = read((RESULTS / name).with_suffix(".json"))
    missed = [row["key"] for row in rows if row["category"] != "correct"]
    assert [failure["key"] for failure in failures] == missed
    assert all(Cause(failure["cause"]) for failure in failures)
    assert sum(bool(failure.get("note")) for failure in failures) == 60
