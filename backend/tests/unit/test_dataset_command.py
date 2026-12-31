"""The test labels are opened only on request, and only once (AC-4, constitution rule 9)."""

import json
from pathlib import Path
from typing import Any

import pytest
from app.ingestion.finqa import DatasetError, RawPage
from app.normalization.pages import Page, build_page
from dataset import count_test_once, report


def record(program: str) -> dict[str, Any]:
    qa = {"program": program, "exe_ans": 1.0, "gold_inds": {"table_1": ""}, "answer": "1"}
    return {"id": "ACME/2020/page_1.pdf-1", "qa": qa}


@pytest.fixture
def pages() -> dict[str, Page]:
    table = (("", "2020"), ("sales", "$ 5829"), ("tax", "-134 ( 134 )"))
    page = build_page(RawPage("ACME/2020/page_1.pdf", (), (), table, table))
    return {f"{split}:ACME/2020/page_1.pdf-1": page for split in ("train", "dev", "test")}


@pytest.fixture
def raw(tmp_path: Path) -> Path:
    """Train and dev only, so opening test.json would fail."""
    for split in ("train", "dev"):
        text = json.dumps([record("add(5829, 134)")])
        (tmp_path / f"{split}.json").write_text(text, encoding="utf-8")
    return tmp_path


def test_report_never_opens_the_test_labels(raw: Path, pages: dict[str, Page]) -> None:
    report(raw, pages, raw / "report.md", raw / "totals.json")

    text = (raw / "report.md").read_text(encoding="utf-8")
    assert "| dev | 2 | 1 (50.00%) | 1 | 0 | 0 | 0 |" in text
    assert "| test |" not in text


def test_test_totals_are_counted_once_and_name_no_question(
    raw: Path, pages: dict[str, Page]
) -> None:
    source = raw / "test.json"
    source.write_text(json.dumps([record("add(5829, 777)")]), encoding="utf-8")
    totals = raw / "totals.json"

    count_test_once(raw, pages, totals)

    assert sum(json.loads(totals.read_text(encoding="utf-8")).values()) == 2
    assert "ACME" not in totals.read_text(encoding="utf-8")
    source.unlink()  # the report must use the stored totals, not the labels
    report(raw, pages, raw / "report.md", totals)
    text = (raw / "report.md").read_text(encoding="utf-8")
    assert "| test | 2 | 1 (50.00%) | 0 | 0 | 1 | 0 |" in text
    assert "777" not in text


def test_second_count_is_refused(raw: Path, pages: dict[str, Page]) -> None:
    totals = raw / "totals.json"
    totals.write_text('{"exact": 1}', encoding="utf-8")

    with pytest.raises(DatasetError, match="already counted"):
        count_test_once(raw, pages, totals)

    assert totals.read_text(encoding="utf-8") == '{"exact": 1}'
