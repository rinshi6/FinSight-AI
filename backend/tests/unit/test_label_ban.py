"""The lint step fails when application code imports labels (AC-7).

Each test gives ruff a small piece of code and says which file it pretends to be.
"""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


def lint(code: str, filename: str) -> str:
    result = subprocess.run(  # noqa: S603 - a fixed command, never user input
        [
            *(sys.executable, "-m", "ruff", "check", "--no-cache", "--select=TID"),
            *("--output-format=concise", f"--stdin-filename={filename}", "-"),
        ],
        input=code,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode in (0, 1), result.stderr  # 2 means that ruff itself failed
    return result.stdout


@pytest.mark.parametrize(
    "code",
    [
        "import app.evaluation.labels",
        "import app.evaluation.labels as harmless",
        "from app.evaluation.labels import load_labels",
        "from app.evaluation import labels",
        "from app import evaluation",
        "def later():\n    from app.evaluation.labels import Label",
        # Another evaluation file could pass the labels on.
        "from app.evaluation.operand_report import Label",
    ],
)
def test_application_code_cannot_import_labels(code: str) -> None:
    output = lint(code + "\n", "backend/app/retrieval/search.py")

    assert "TID251" in output
    assert "rule 2" in output  # the message says why


@pytest.mark.parametrize(
    ("code", "filename"),
    [
        ("from ..evaluation import labels\n", "backend/app/retrieval/search.py"),
        ("from .evaluation import labels\n", "backend/app/main.py"),
    ],
)
def test_relative_import_cannot_go_around_the_ban(code: str, filename: str) -> None:
    assert "TID25" in lint(code, filename)


@pytest.mark.parametrize(
    "filename",
    [
        "backend/app/evaluation/operand_report.py",
        "backend/tests/unit/test_labels.py",
        "scripts/dataset.py",
        "notebooks/finqa_eda.ipynb.py",
    ],
)
def test_code_outside_the_application_may_import_labels(filename: str) -> None:
    assert "TID251" not in lint("from app.evaluation.labels import load_labels\n", filename)
