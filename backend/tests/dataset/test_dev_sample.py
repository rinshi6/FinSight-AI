"""The stored tuning sample is the one the code picks from the real dev split (AC-6)."""

import json
from collections import Counter
from pathlib import Path

import pytest
from app.evaluation.labels import Label, load_labels
from app.evaluation.tuning_sample import pick_sample, stratum

pytestmark = pytest.mark.dataset

SAMPLE = Path(__file__).resolve().parents[3] / "evaluation" / "dev_sample_100.json"


@pytest.fixture(scope="module")
def dev(raw_folder: Path) -> dict[str, Label]:
    return load_labels(raw_folder, "dev")


def test_stored_sample_can_be_rebuilt(dev: dict[str, Label]) -> None:
    stored = json.loads(SAMPLE.read_text(encoding="utf-8"))

    assert stored == pick_sample(dev.values(), 100)
    assert len(set(stored)) == 100
    assert dev.keys() >= set(stored)  # a list of dev IDs and nothing else


def test_every_group_is_within_one_question_of_its_share(dev: dict[str, Label]) -> None:
    everyone = Counter(stratum(label) for label in dev.values())
    sample = Counter(stratum(dev[key]) for key in json.loads(SAMPLE.read_text(encoding="utf-8")))

    assert len(everyone) == 9
    for group, count in everyone.items():
        assert abs(sample[group] - 100 * count / len(dev)) < 1, group
