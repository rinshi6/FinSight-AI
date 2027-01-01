"""The checks on every correct program, and on damaged copies of them (AC-1 to AC-4)."""

from collections import Counter
from pathlib import Path

import pytest
from app.evaluation.labels import load_labels
from app.evaluation.seeded_errors import Seeded, results, to_markdown
from app.ingestion.finqa import FinQA
from app.normalization.pages import Page
from app.verification.checks import HARD

pytestmark = pytest.mark.dataset

REPORT = Path(__file__).resolve().parents[3] / "docs" / "verification-report.md"

type Results = dict[str, tuple[list[Seeded], list[tuple[str, ...]]]]


@pytest.fixture(scope="module")
def found(finqa: FinQA, pages: list[Page], raw_folder: Path) -> Results:
    by_document = {page.raw.document_id: page for page in pages}
    of_question = {key: by_document[q.document_id] for key, q in finqa.questions.items()}
    texts = {key: q.question for key, q in finqa.questions.items()}
    return {
        split: results(load_labels(raw_folder, split).values(), texts, of_question)
        for split in ("train", "dev")
    }


def test_the_hard_checks_never_fail_on_a_correct_program(found: Results) -> None:
    alarms = [failed for _, each in found.values() for failed in each]
    names = Counter(name for failed in alarms for name in failed)

    assert len(alarms) > 6000
    assert not any(names[name] for name in HARD)


def test_the_stored_report_is_up_to_date(found: Results) -> None:
    seeded = {split: each[0] for split, each in found.items()}
    alarms = {split: each[1] for split, each in found.items()}

    assert REPORT.read_text(encoding="utf-8") == to_markdown(seeded, alarms), (
        "Rebuild it with: uv run python scripts/dataset.py"
    )
