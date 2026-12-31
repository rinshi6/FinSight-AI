"""Picks a small set of questions with the same mix as the whole split.

Tuning on all 883 dev questions costs almost nine times more than tuning on 100, so the 100
have to stand for the rest.
"""

import hashlib
from collections import defaultdict
from collections.abc import Iterable

from app.evaluation.labels import Label
from app.evaluation.operand_report import STEP


def stratum(label: Label) -> tuple[int, str]:
    """The kind of question: 1, 2 or 3 or more steps, and where its evidence is."""
    kinds = {evidence_id.split("_")[0] for evidence_id in label.gold_inds}
    return min(len(STEP.findall(label.program)), 3), "both" if len(kinds) > 1 else kinds.pop()


def pick_sample(labels: Iterable[Label], size: int) -> list[str]:
    """Return question keys in alphabetical order, so the order gives no kinds away."""
    groups: defaultdict[tuple[int, str], list[str]] = defaultdict(list)
    for label in labels:
        groups[stratum(label)].append(label.key)
    total = sum(map(len, groups.values()))

    # Give each group the whole part of its share. The places that are left go to the groups
    # that lost most by rounding down.
    seats = {group: size * len(keys) // total for group, keys in groups.items()}
    by_loss = sorted(groups, key=lambda group: (-(size * len(groups[group]) % total), group))
    for group in by_loss[: size - sum(seats.values())]:
        seats[group] += 1

    # A hash looks random but depends only on the key, so there is no seed to remember.
    return sorted(
        key for group, keys in groups.items() for key in sorted(keys, key=_hash)[: seats[group]]
    )


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()
