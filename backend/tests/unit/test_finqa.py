"""Only allowlisted fields leave the raw files, and no record replaces another (AC-3, AC-8)."""

import json
from pathlib import Path
from typing import Any

import pytest
from app.ingestion.finqa import SPLITS, DatasetError, Question, load_finqa

SECRET = "must-not-leak"  # noqa: S105 - marks forbidden fields, not a password


def record(id: str = "ACME/2020/page_1.pdf-1", question: str = "what?") -> dict[str, Any]:
    """An invented record with a marker in every field that inference may not see."""
    return {
        "id": id,
        "filename": id.rsplit("-", 1)[0],
        "pre_text": ["before ."],
        "post_text": ["after ."],
        "table": [["", "2020"], ["sales", "$ 5"]],
        "table_ori": [["", "2020"], ["Sales", "$5"]],
        "qa": {
            "question": question,
            "answer": SECRET,
            "program": SECRET,
            "exe_ans": SECRET,
            "gold_inds": {"table_1": SECRET},
            "model_input": [["table_1", SECRET]],
            "invented_field": SECRET,
        },
        "table_retrieved": [{"ind": SECRET}],
        "another_invented_field": {SECRET: SECRET},
    }


def write_splits(folder: Path, **splits: list[dict[str, Any]]) -> None:
    for split in SPLITS:
        text = json.dumps(splits.get(split, []))
        (folder / f"{split}.json").write_text(text, encoding="utf-8")


def test_nothing_outside_the_allowlist_is_copied(tmp_path: Path) -> None:
    write_splits(tmp_path, dev=[record()])

    finqa = load_finqa(tmp_path)

    assert finqa.questions == {
        "dev:ACME/2020/page_1.pdf-1": Question(
            key="dev:ACME/2020/page_1.pdf-1",
            split="dev",
            document_id="ACME/2020/page_1.pdf",
            question="what?",
        )
    }
    page = finqa.pages["ACME/2020/page_1.pdf"]
    assert (page.pre_text, page.post_text) == (("before .",), ("after .",))
    assert page.table == (("", "2020"), ("sales", "$ 5"))
    assert page.table_ori == (("", "2020"), ("Sales", "$5"))
    assert SECRET not in repr(finqa)


def test_same_id_in_two_splits_keeps_both_questions(tmp_path: Path) -> None:
    write_splits(
        tmp_path, test=[record(question="first?")], private_test=[record(question="second?")]
    )

    finqa = load_finqa(tmp_path)

    assert [(q.split, q.question) for q in finqa.questions.values()] == [
        ("test", "first?"),
        ("private_test", "second?"),
    ]
    assert len(finqa.pages) == 1


def test_repeated_key_is_an_error(tmp_path: Path) -> None:
    write_splits(tmp_path, dev=[record(question="first?"), record(question="second?")])

    with pytest.raises(DatasetError, match=r"dev:ACME/2020/page_1\.pdf-1"):
        load_finqa(tmp_path)


def test_page_with_two_versions_is_an_error(tmp_path: Path) -> None:
    changed = record(id="ACME/2020/page_1.pdf-2")
    changed["table"][1][1] = "$ 6"
    write_splits(tmp_path, train=[record()], dev=[changed])

    with pytest.raises(DatasetError, match=r"ACME/2020/page_1\.pdf"):
        load_finqa(tmp_path)
