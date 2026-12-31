"""The real files hold what the dataset analysis says (AC-2, AC-8)."""

import json
from collections import Counter
from pathlib import Path

import pytest
from app.ingestion.finqa import FinQA

pytestmark = pytest.mark.dataset


def test_split_sizes_and_pages(finqa: FinQA) -> None:
    sizes = Counter(question.split for question in finqa.questions.values())

    assert sizes == {"train": 6251, "dev": 883, "test": 1147, "private_test": 919}
    assert len(finqa.pages) == 2789
    assert {question.document_id for question in finqa.questions.values()} == set(finqa.pages)


def test_shared_ids_keep_both_questions(finqa: FinQA, raw_folder: Path) -> None:
    source = {
        split: {
            record["id"]: record["qa"]["question"]
            for record in json.loads((raw_folder / f"{split}.json").read_text(encoding="utf-8"))
        }
        for split in ("test", "private_test")
    }
    shared = source["test"].keys() & source["private_test"].keys()

    assert len(shared) == 726
    for split, questions in source.items():
        for id in shared:
            assert finqa.questions[f"{split}:{id}"].question == questions[id]
