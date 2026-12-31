"""The stored categories, judged again against the labels (AC-2)."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from app.evaluation.labels import load_labels
from app.evaluation.metrics import judge

pytestmark = pytest.mark.dataset

ROOT = Path(__file__).resolve().parents[3]
RUN = ROOT / "evaluation" / "results" / "baseline_answer.v1-gpt-6-luna-low-883.jsonl"


def value(stored: str | None) -> Decimal | bool | None:
    if stored in ("yes", "no"):
        return stored == "yes"
    return None if stored is None else Decimal(stored)


def test_every_stored_category_is_right() -> None:
    labels = load_labels(ROOT / "data" / "raw", "dev")
    rows = [json.loads(line) for line in RUN.read_text(encoding="utf-8").splitlines()]

    assert {row["key"] for row in rows} == labels.keys()
    for row in rows:
        expected = labels[row["key"]].exe_ans
        assert judge(value(row["prediction"]), expected) == row["category"], row["key"]


@pytest.mark.parametrize(
    "path", sorted((ROOT / "evaluation/results/retrieval").glob("page-*.jsonl"))
)
def test_stored_searches_were_judged_by_the_real_evidence(path: Path) -> None:
    labels = load_labels(ROOT / "data" / "raw", "dev")
    for row in map(json.loads, path.read_text(encoding="utf-8").splitlines()):
        assert row["gold"].keys() == labels[row["key"]].gold_inds.keys(), row["key"]
