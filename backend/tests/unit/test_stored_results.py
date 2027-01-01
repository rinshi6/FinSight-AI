"""The results in the repository: complete, and their totals follow from the predictions (AC-2)."""

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

RESULTS = Path(__file__).resolve().parents[3] / "evaluation" / "results"
RUNS = sorted(RESULTS.glob("*.json"))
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
    assert all(row["key"].startswith("dev:") for row in predictions)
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
