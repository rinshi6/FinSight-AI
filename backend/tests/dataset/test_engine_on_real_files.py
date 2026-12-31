"""The product engine against the benchmark, on every program of train and dev (AC-5)."""

from collections import Counter
from pathlib import Path

import pytest
from app.evaluation.engine_report import Comparison, Outcome, compare, to_markdown
from app.evaluation.labels import load_labels
from app.ingestion.finqa import FinQA
from app.normalization.pages import Page

pytestmark = pytest.mark.dataset

REPORT = Path(__file__).resolve().parents[3] / "docs" / "engine-report.md"


@pytest.fixture(scope="module")
def results(finqa: FinQA, pages: list[Page], raw_folder: Path) -> dict[str, list[Comparison]]:
    by_document = {page.raw.document_id: page for page in pages}
    return {
        split: [
            compare(label, by_document[finqa.questions[key].document_id])
            for key, label in load_labels(raw_folder, split).items()
        ]
        for split in ("train", "dev")
    }


def test_an_accepted_program_never_gives_another_result(
    results: dict[str, list[Comparison]],
) -> None:
    everything = [c for comparisons in results.values() for c in comparisons]
    count = Counter(c.outcome for c in everything)

    assert len(everything) == 7134
    assert [c.key for c in everything if c.outcome is Outcome.DIFFERENT] == []
    assert count[Outcome.SAME] > 6000  # so that the check above has something to check


def test_stored_report_is_up_to_date(results: dict[str, list[Comparison]]) -> None:
    assert REPORT.read_text(encoding="utf-8") == to_markdown(results), (
        "Rebuild it with: uv run python scripts/dataset.py"
    )
