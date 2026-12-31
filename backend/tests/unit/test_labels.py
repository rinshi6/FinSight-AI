"""Labels load only for splits that have them (behaviour 8)."""

import json
from pathlib import Path
from typing import Any

import pytest
from app.evaluation.labels import LABELLED_SPLITS, Label, load_labels
from app.ingestion.finqa import DatasetError


def record(id: str = "ACME/2020/page_1.pdf-1") -> dict[str, Any]:
    return {
        "id": id,
        "qa": {
            "question": "what?",
            "program": "divide(5, 4)",
            "exe_ans": 1.25,
            "gold_inds": {"table_1": "sales is 5 ;", "text_0": "costs were 4 ."},
            "answer": "125%",
        },
    }


def write(folder: Path, split: str, records: list[dict[str, Any]]) -> None:
    (folder / f"{split}.json").write_text(json.dumps(records), encoding="utf-8")


def test_label_has_the_same_key_as_its_question(tmp_path: Path) -> None:
    write(tmp_path, "dev", [record()])

    assert load_labels(tmp_path, "dev") == {
        "dev:ACME/2020/page_1.pdf-1": Label(
            key="dev:ACME/2020/page_1.pdf-1",
            program="divide(5, 4)",
            exe_ans=1.25,
            gold_inds={"table_1": "sales is 5 ;", "text_0": "costs were 4 ."},
            answer="125%",
        )
    }


def test_only_the_requested_split_is_opened(tmp_path: Path) -> None:
    """Opening the test labels must be a deliberate act, so there is no "load everything"."""
    write(tmp_path, "train", [record()])  # the other files do not even exist

    assert len(load_labels(tmp_path, "train")) == 1


def test_private_test_has_no_labels(tmp_path: Path) -> None:
    write(tmp_path, "private_test", [{"id": "x", "qa": {"question": "what?"}}])

    assert "private_test" not in LABELLED_SPLITS
    with pytest.raises(DatasetError, match="private_test has no labels"):
        load_labels(tmp_path, "private_test")


def test_repeated_key_is_an_error(tmp_path: Path) -> None:
    write(tmp_path, "dev", [record(), record()])

    with pytest.raises(DatasetError, match="appears twice"):
        load_labels(tmp_path, "dev")
