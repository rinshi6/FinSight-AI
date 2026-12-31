"""Every labelled question has exactly one label, and only those do (behaviour 8)."""

from pathlib import Path

import pytest
from app.evaluation.labels import load_labels
from app.ingestion.finqa import FinQA

pytestmark = pytest.mark.dataset


@pytest.mark.parametrize("split", ["train", "dev"])
def test_labels_belong_to_the_questions(finqa: FinQA, raw_folder: Path, split: str) -> None:
    labels = load_labels(raw_folder, split)

    assert labels.keys() == {key for key, q in finqa.questions.items() if q.split == split}
    assert all(label.program and label.gold_inds for label in labels.values())
