"""Reciprocal Rank Fusion: combine rankings by position, because their scores have other scales."""

import math
from collections.abc import Sequence

CONSTANT = 60  # as published. On train, 5 to 60 differed by 0.1 points


def fuse(rankings: Sequence[Sequence[str]]) -> list[tuple[str, float]]:
    """Each ranking gives a unit 1 / (60 + rank). Equal sums go to the best single place."""
    places: dict[str, list[int]] = {}
    for ranking in rankings:
        for rank, unit in enumerate(ranking, start=1):
            places.setdefault(unit, []).append(rank)
    # fsum, because adding the same numbers in another order can change the last digit.
    scores = {unit: math.fsum(1 / (CONSTANT + r) for r in ranks) for unit, ranks in places.items()}
    order = sorted(places, key=lambda unit: (-scores[unit], min(places[unit]), unit))
    return [(unit, scores[unit]) for unit in order]
