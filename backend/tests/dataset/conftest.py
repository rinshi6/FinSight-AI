"""Dataset tests read the real FinQA files, which are downloaded and never committed."""

from pathlib import Path

import pytest
from app.ingestion.download import FINQA_FILES
from app.ingestion.finqa import FinQA, load_finqa
from app.normalization.pages import Page, build_page

RAW = Path(__file__).resolve().parents[3] / "data" / "raw"


@pytest.fixture(scope="session")
def raw_folder() -> Path:
    missing = [file.name for file in FINQA_FILES if not (RAW / file.name).exists()]
    if missing:
        # Fail, not skip: a skipped test looks like a passing one.
        pytest.fail(
            f"FinQA is not in data/raw (missing: {', '.join(missing)}). "
            "Download it with: uv run python scripts/dataset.py",
            pytrace=False,
        )
    return RAW


@pytest.fixture(scope="session")
def finqa(raw_folder: Path) -> FinQA:
    return load_finqa(raw_folder)


@pytest.fixture(scope="session")
def pages(finqa: FinQA) -> list[Page]:
    return [build_page(raw) for raw in finqa.pages.values()]
