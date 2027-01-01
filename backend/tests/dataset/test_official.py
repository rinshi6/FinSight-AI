"""The official script and our wrapper give the same score (AC-3)."""

import json
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from app.calculation.engine import calculate
from app.evaluation.engine_report import runnable
from app.evaluation.finqa_format import tokens
from app.evaluation.labels import load_labels
from app.evaluation.official import score
from app.ingestion.finqa import load_finqa
from app.normalization.pages import build_page
from app.workflow.answer import Answer

pytestmark = [pytest.mark.dataset, pytest.mark.official]


@pytest.fixture(scope="module", autouse=True)
def script(raw_folder: Path) -> Iterator[subprocess.Popen[str]]:
    """The unchanged script. It starts first and runs while the wrapper is tested."""
    files = [raw_folder / name for name in ("evaluate.py", "example_predictions.json", "test.json")]
    command = [sys.executable, "-I", *map(str, files)]
    with subprocess.Popen(  # noqa: S603 - a fixed command with checked files
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8"
    ) as process:
        yield process
        process.kill()


def test_our_wrapper_gives_the_known_scores(raw_folder: Path) -> None:
    predictions = json.loads((raw_folder / "example_predictions.json").read_text(encoding="utf-8"))
    result = score(raw_folder, "test", {each["id"]: each["predicted"] for each in predictions})

    assert len(result.questions) == 1050
    assert round(result.execution_accuracy, 4) == 0.7
    assert round(result.program_accuracy, 4) == 0.6876


def test_gold_programs_survive_our_engine_and_our_format(raw_folder: Path) -> None:
    """If our format were wrong, the official score of our system would be wrong too."""
    finqa, written = load_finqa(raw_folder), {}
    for key, label in load_labels(raw_folder, "dev").items():
        page = build_page(finqa.pages[finqa.questions[key].document_id])
        if program := runnable(label, page):
            calculation = calculate(program, page.evidence)
            answer = Answer("answered", "", calculation, None, (), (), program=program)
            written[key.removeprefix("dev:")] = tokens(answer, page.evidence)
    result = score(raw_folder, "dev", written)

    assert len(written) > 750
    assert result.execution_accuracy > 0.99
    assert result.program_accuracy > 0.95


def test_the_unchanged_script_gives_them_too(script: subprocess.Popen[str]) -> None:
    output, _ = script.communicate()
    scores = dict(re.findall(r"^(All|Exe acc|Prog acc): +([\d.]+)$", output, re.M))

    assert script.returncode == 0, output
    assert scores["All"] == "1050"
    assert round(float(scores["Exe acc"]), 4) == 0.7
    assert round(float(scores["Prog acc"]), 4) == 0.6876
