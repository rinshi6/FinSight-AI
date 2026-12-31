"""Recall, MRR and the paired interval, checked against results worked out by hand (AC-3)."""

from typing import Any

import pytest
from app.evaluation.retrieval import (
    PageRank,
    Ranking,
    choose_default,
    difference,
    rank_page,
    summarise,
    summarise_pages,
)


def ranking(key: str, gold: dict[str, int | None], kinds: str = "table") -> Ranking:
    return Ranking(key=key, kind=kinds, gold_ranks=gold, first=())


RANKINGS = [
    ranking("a", {"table_1": 1}),
    ranking("b", {"table_1": 2, "text_4": 6}, "both"),
    ranking("c", {"text_1": 4}, "text"),
    ranking("d", {"text_1": None, "text_2": None}, "text"),
]


def test_worked_example() -> None:
    summary = summarise(RANKINGS)

    assert summary["questions"] == 4
    # a finds 1 of 1. b finds 0, 1, 1 of 2. c finds 0, 0, 1 of 1. d finds nothing.
    assert summary["recall"] == {"1": 0.25, "3": 0.375, "5": 0.625}
    assert summary["all_found_at_5"] == 0.5
    assert summary["mrr"] == round((1 + 1 / 2 + 1 / 4 + 0) / 4, 4)
    assert summary["by_evidence"]["text"] == {"questions": 2, "recall_3": 0.0, "recall_5": 0.5}


def test_a_miss_stays_in_the_count() -> None:
    assert summarise([RANKINGS[0], RANKINGS[3]])["recall"]["5"] == 0.5


def test_a_clear_difference_and_none() -> None:
    good = [ranking(str(i), {"x": 1}) for i in range(50)]
    bad = [ranking(str(i), {"x": None if i % 2 else 1}) for i in range(50)]

    clear = difference(good, bad, 3)
    assert clear["mean"] == 0.5
    assert 0.3 < clear["interval_95"][0] < 0.5 < clear["interval_95"][1] < 0.7
    assert clear["clear"] is True
    assert difference(good, good, 3) == {"mean": 0.0, "interval_95": [0.0, 0.0], "clear": False}


def test_the_interval_is_the_same_every_time() -> None:
    other = [ranking(r.key, dict.fromkeys(r.gold_ranks, 1)) for r in RANKINGS]
    assert difference(RANKINGS, other, 3) == difference(RANKINGS, other, 3)


def test_only_the_same_questions_can_be_compared() -> None:
    with pytest.raises(ValueError, match="same questions"):
        difference(RANKINGS, RANKINGS[:3], 3)


def test_the_rank_of_the_own_page_counts_pages_and_not_units() -> None:
    returned = ["A/1#text_0", "A/1#table_2", "B/2#text_9", "C/3#text_1"]

    assert rank_page("q", "A/1", returned) == PageRank("q", 1)
    assert rank_page("q", "B/2", returned) == PageRank("q", 2)
    assert rank_page("q", "D/4", returned) == PageRank("q", None)
    ranks = [PageRank("a", 1), PageRank("b", 4), PageRank("c", None), PageRank("d", 10)]
    assert summarise_pages(ranks) == {
        "questions": 4,
        "own_page_in_first": {"1": 0.25, "3": 0.25, "5": 0.5, "10": 0.75},
    }


UP, SAME, DOWN = ({"interval_95": pair} for pair in ([0.01, 0.03], [-0.01, 0.01], [-0.03, -0.01]))


@pytest.mark.parametrize(
    ("page", "all_pages", "expected"),
    [
        ((SAME, SAME, SAME), (SAME, SAME, SAME), "keyword"),
        ((UP, SAME, SAME), (SAME, SAME, SAME), "semantic"),
        ((SAME, UP, SAME), (SAME, UP, SAME), "hybrid"),
        ((SAME, SAME, SAME), (SAME, UP, SAME), "hybrid"),
        ((SAME, SAME, DOWN), (SAME, UP, UP), "hybrid"),  # better here, worse there
        ((UP, UP, UP), (UP, UP, UP), "reranked"),
    ],
)
def test_the_rule_for_the_default(
    page: tuple[Any, ...], all_pages: tuple[Any, ...], expected: str
) -> None:
    def against_all(results: tuple[Any, ...]) -> dict[tuple[str, str], Any]:
        methods = ("semantic", "hybrid", "reranked")
        others = ("keyword", *methods)
        return {
            (m, other): result
            for m, result in zip(methods, results, strict=True)
            for other in others
        }

    assert choose_default(against_all(page), against_all(all_pages)) == expected
