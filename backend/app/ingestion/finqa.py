"""Reads the raw FinQA files and copies only what inference may see.

The raw files hold labels, and some hide under harmless names. So every copied field is
named here, and a field that is not named cannot leak (constitution, rule 2).
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SPLITS = ("train", "dev", "test", "private_test")


class DatasetError(Exception):
    """The files contradict something that the rest of the system relies on."""


@dataclass(frozen=True)
class Question:
    """Everything inference may know about a question."""

    key: str  # "{split}:{FinQA id}", because test and private_test share IDs
    split: str
    document_id: str
    question: str


@dataclass(frozen=True)
class RawPage:
    """One page exactly as FinQA has it."""

    document_id: str
    pre_text: tuple[str, ...]
    post_text: tuple[str, ...]
    table: tuple[tuple[str, ...], ...]
    table_ori: tuple[tuple[str, ...], ...]  # before FinQA cleaned it


@dataclass(frozen=True)
class FinQA:
    questions: dict[str, Question]  # by key
    pages: dict[str, RawPage]  # by document ID


def load_finqa(folder: Path) -> FinQA:
    """Load every split. Each page is stored once, however many questions ask about it."""
    questions: dict[str, Question] = {}
    pages: dict[str, RawPage] = {}
    for split in SPLITS:
        for record in json.loads((folder / f"{split}.json").read_text(encoding="utf-8")):
            question = Question(
                key=f"{split}:{record['id']}",
                split=split,
                document_id=record["filename"],
                question=record["qa"]["question"],
            )
            if question.key in questions:
                raise DatasetError(f"{question.key} appears twice, so one would replace the other")
            questions[question.key] = question

            page = _copy_page(record)
            if pages.setdefault(page.document_id, page) != page:
                raise DatasetError(f"{page.document_id} has two different versions")
    return FinQA(questions, pages)


def _copy_page(record: dict[str, Any]) -> RawPage:
    return RawPage(
        document_id=record["filename"],
        pre_text=tuple(record["pre_text"]),
        post_text=tuple(record["post_text"]),
        table=tuple(tuple(row) for row in record["table"]),
        table_ori=tuple(tuple(row) for row in record["table_ori"]),
    )
