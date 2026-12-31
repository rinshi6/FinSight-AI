"""How well a search finds the evidence that FinQA labels. These are our own metrics.

Only the page of the question is searched, because FinQA labels no other page.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

CUTOFFS = (1, 3, 5)
RESAMPLES = 10_000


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


def difference(first: Sequence[Ranking], second: Sequence[Ranking], cutoff: int) -> dict[str, Any]:
    """The first method's recall minus the second's, question by question.

    A paired bootstrap: draw the questions again 10,000 times and see how much the mean moves.
    """
    if [each.key for each in first] != [each.key for each in second]:
        raise ValueError("both methods must have the same questions in the same order")
    gaps = np.array(
        [a.recall(cutoff) - b.recall(cutoff) for a, b in zip(first, second, strict=True)]
    )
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
