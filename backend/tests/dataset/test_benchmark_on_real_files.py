"""Every gold program gives FinQA's stored result (AC-1)."""

from pathlib import Path

import pytest
from app.evaluation.benchmark import InvalidProgram, execute, format_program, parse
from app.evaluation.labels import LABELLED_SPLITS, load_labels
from app.ingestion.finqa import FinQA

pytestmark = pytest.mark.dataset


def test_all_gold_programs_give_the_stored_result(finqa: FinQA, raw_folder: Path) -> None:
    checked = 0
    different = []
    for split in LABELLED_SPLITS:
        for key, label in load_labels(raw_folder, split).items():
            table = finqa.pages[finqa.questions[key].document_id].table
            checked += 1
            try:
                steps = parse(label.program)
                same = execute(steps, table) == label.exe_ans
                same = same and format_program(steps) == label.program
            except InvalidProgram:
                same = False
            if not same:
                different.append(key)  # only the key, because test labels stay unseen

    assert checked == 8281
    assert different == []
