"""How well a search finds what FinQA labels. These are our own metrics.

Evidence is only measured within the page of the question, because FinQA labels no other page.
Across all pages, we measure how early the question's own page appears.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

CUTOFFS = (1, 3, 5)
PAGE_CUTOFFS = (1, 3, 5, 10)
RESAMPLES = 10_000

# (method, compared with) -> the result of difference() at 5
type Comparisons = Mapping[tuple[str, str], Mapping[str, Any]]


@dataclass(frozen=True)
class Ranking:
    key: str
    kind: str  # where the evidence is: text, table or both
    gold_ranks: Mapping[str, int | None]  # None if the search did not return the unit
    first: tuple[str, ...]  # the first results, for reading

    def recall(self, cutoff: int) -> float:
        found = sum(rank is not None and rank <= cutoff for rank in self.gold_ranks.values())
        return found / len(self.gold_ranks)

    @property
    def reciprocal_rank(self) -> float:
        return max((1 / rank for rank in self.gold_ranks.values() if rank), default=0.0)


def rank_gold(
    key: str, kind: str, gold: Sequence[str], returned: Sequence[str], show: int = 10
) -> Ranking:
    places = {unit: rank for rank, unit in enumerate(returned, start=1)}
    ranks = {unit: places.get(unit) for unit in gold}
    return Ranking(key, kind, ranks, tuple(returned[:show]))


def summarise(rankings: Sequence[Ranking]) -> dict[str, Any]:
    kinds = sorted({each.kind for each in rankings})
    return {
        "questions": len(rankings),
        "recall": {str(cutoff): _mean(rankings, cutoff) for cutoff in CUTOFFS},
        "all_found_at_5": round(sum(each.recall(5) == 1 for each in rankings) / len(rankings), 4),
        "mrr": round(sum(each.reciprocal_rank for each in rankings) / len(rankings), 4),
        "by_evidence": {
            kind: {
                "questions": len(group),
                "recall_3": _mean(group, 3),
                "recall_5": _mean(group, 5),
            }
            for kind in kinds
            for group in [[each for each in rankings if each.kind == kind]]
        },
    }


def _mean(rankings: Sequence[Ranking], cutoff: int) -> float:
    return round(sum(each.recall(cutoff) for each in rankings) / len(rankings), 4)


@dataclass(frozen=True)
class PageRank:
    key: str
    rank: int | None  # of the question's own page, None if the search did not reach it

    def recall(self, cutoff: int) -> float:
        return float(self.rank is not None and self.rank <= cutoff)


def rank_page(key: str, document_id: str, returned: Sequence[str]) -> PageRank:
    """The place of the page among the different pages of the returned units."""
    pages = list(dict.fromkeys(unit.partition("#")[0] for unit in returned))
    return PageRank(key, pages.index(document_id) + 1 if document_id in pages else None)


def summarise_pages(ranks: Sequence[PageRank]) -> dict[str, Any]:
    found = {
        str(cutoff): round(sum(each.recall(cutoff) for each in ranks) / len(ranks), 4)
        for cutoff in PAGE_CUTOFFS
    }
    return {"questions": len(ranks), "own_page_in_first": found}


def difference(
    first: Sequence[Ranking | PageRank], second: Sequence[Ranking | PageRank], cutoff: int
) -> dict[str, Any]:
    """The first method's recall minus the second's, question by question."""
    if [each.key for each in first] != [each.key for each in second]:
        raise ValueError("both methods must have the same questions in the same order")
    return paired_interval(
        [a.recall(cutoff) - b.recall(cutoff) for a, b in zip(first, second, strict=True)]
    )


def paired_interval(differences: Sequence[float]) -> dict[str, Any]:
    """The mean and how much it moves in a paired bootstrap, where questions are drawn again
    10,000 times."""
    gaps = np.array(differences)
    random = np.random.default_rng(0)  # fixed, so a repeated run gives the same interval
    means = np.array(
        [gaps[random.integers(0, len(gaps), len(gaps))].mean() for _ in range(RESAMPLES)]
    )
    low, high = (round(float(value), 4) for value in np.percentile(means, [2.5, 97.5]))
    return {
        "mean": round(float(gaps.mean()), 4),
        "interval_95": [low, high],
        "clear": low > 0 or high < 0,
    }


def choose_default(page: Comparisons, all_pages: Comparisons) -> str:
    """The rule from the Phase 8 spec, which was fixed before the first dev result.

    From simple to complex, a method replaces the current choice if it is clearly better in one
    of the two comparisons and not clearly worse in the other.
    """
    order = ("keyword", "semantic", "hybrid", "reranked")
    choice = order[0]
    for method in order[1:]:
        intervals = [group[method, choice]["interval_95"] for group in (page, all_pages)]
        better = any(low > 0 for low, _ in intervals)
        worse = any(high < 0 for _, high in intervals)
        if better and not worse:
            choice = method
    return choice
