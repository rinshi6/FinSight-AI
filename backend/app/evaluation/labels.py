"""The only code that reads FinQA's answers. Lint stops the application from importing it."""

import json
from dataclasses import dataclass
from pathlib import Path

from app.ingestion.finqa import DatasetError

LABELLED_SPLITS = ("train", "dev", "test")


@dataclass(frozen=True)
class Label:
    key: str  # the same key as the question
    program: str
    exe_ans: float | str  # a number, or "yes" or "no"
    gold_inds: dict[str, str]  # FinQA evidence ID, such as "table_1", to its text
    answer: str  # written by a person; can be empty or disagree with exe_ans


def load_labels(folder: Path, split: str) -> dict[str, Label]:
    """Read one split. There is no way to load all, so using test is always a clear choice."""
    if split not in LABELLED_SPLITS:
        raise DatasetError(f"{split} has no labels")
    labels: dict[str, Label] = {}
    for record in json.loads((folder / f"{split}.json").read_text(encoding="utf-8")):
        qa = record["qa"]
        label = Label(
            key=f"{split}:{record['id']}",
            program=qa["program"],
            exe_ans=qa["exe_ans"],
            gold_inds=qa["gold_inds"],
            answer=qa["answer"],
        )
        if label.key in labels:
            raise DatasetError(f"{label.key} appears twice, so one would replace the other")
        labels[label.key] = label
    return labels
