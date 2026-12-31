"""Gold operands from train and dev, against the parsed pages (AC-4)."""

from pathlib import Path

import pytest
from app.evaluation.labels import load_labels
from app.evaluation.operand_report import Match, Operand, compare, to_markdown
from app.ingestion.finqa import FinQA
from app.normalization.pages import Page

pytestmark = pytest.mark.dataset

REPORT = Path(__file__).resolve().parents[3] / "docs" / "operand-exceptions.md"


@pytest.fixture(scope="module")
def results(finqa: FinQA, pages: list[Page], raw_folder: Path) -> dict[str, list[Operand]]:
    by_document = {page.raw.document_id: page for page in pages}
    return {
        split: [
            operand
            for key, label in load_labels(raw_folder, split).items()
            for operand in compare(label, by_document[finqa.questions[key].document_id])
        ]
        for split in ("train", "dev")
    }


def test_no_operand_on_a_page_is_missed(results: dict[str, list[Operand]]) -> None:
    operands = [operand for split in results.values() for operand in split]

    assert len(operands) == 16135
    assert [operand for operand in operands if operand.match is Match.MISSED] == []


@pytest.mark.parametrize("split", ["train", "dev"])
def test_at_least_95_percent_match_exactly(results: dict[str, list[Operand]], split: str) -> None:
    exact = sum(operand.match is Match.EXACT for operand in results[split])

    assert exact / len(results[split]) >= 0.95


def test_stored_report_is_up_to_date(results: dict[str, list[Operand]]) -> None:
    assert REPORT.read_text(encoding="utf-8") == to_markdown(results), (
        "Rebuild it with: uv run python scripts/dataset.py"
    )
