"""The stored search results: complete, and their totals follow from the ranks (AC-3)."""

import json
from pathlib import Path
from typing import Any

import pytest
from app.evaluation.retrieval import PageRank, Ranking, summarise, summarise_pages
from app.retrieval.search import DEFAULT_METHOD

FOLDER = Path(__file__).resolve().parents[3] / "evaluation" / "results" / "retrieval"
RUNS = sorted(FOLDER.glob("page-*.json"))


def test_there_is_a_stored_run() -> None:
    assert RUNS


@pytest.mark.parametrize("path", RUNS, ids=lambda path: path.stem)
def test_totals_follow_from_the_stored_ranks(path: Path) -> None:
    summary: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    rows = [
        json.loads(line)
        for line in path.with_suffix(".jsonl").read_text(encoding="utf-8").splitlines()
    ]

    for method, stored in summary["methods"].items():
        rankings = [
            Ranking(row["key"], row["kind"], row["gold"], tuple(row["first"]))
            for row in rows
            if row["method"] == method
        ]
        assert len({each.key for each in rankings}) == len(rankings) == 883
        assert all(each.key.startswith("dev:") for each in rankings)
        assert summarise(rankings) == stored
        for each in rankings:  # the ranks agree with the list of first results
            for unit, rank in each.gold_ranks.items():
                if rank is not None and rank <= len(each.first):
                    assert each.first[rank - 1] == unit


def test_totals_across_all_pages_follow_from_the_stored_ranks() -> None:
    path = FOLDER / "all_pages-four-methods.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    lines = path.with_suffix(".jsonl").read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines]

    assert set(summary["methods"]) == {"keyword", "semantic", "hybrid", "reranked"}
    for method, stored in summary["methods"].items():
        ranks = [PageRank(r["key"], r["page_rank"]) for r in rows if r["method"] == method]
        assert len({each.key for each in ranks}) == len(ranks) == 883
        assert summarise_pages(ranks) == stored


def test_the_default_is_the_one_that_the_rule_chose() -> None:
    for name in ("page", "all_pages"):
        summary = json.loads((FOLDER / f"{name}-four-methods.json").read_text(encoding="utf-8"))
        assert summary["default_by_the_rule"] == DEFAULT_METHOD
