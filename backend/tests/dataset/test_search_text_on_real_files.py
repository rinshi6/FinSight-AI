"""Every labelled value of every real row stands next to its column header (AC-1)."""

import pytest
from app.normalization.pages import Page
from app.retrieval.search_text import search_text

pytestmark = pytest.mark.dataset


def test_every_value_keeps_its_header_and_row_label(pages: list[Page]) -> None:
    rows = values = 0
    for page in pages:
        for unit in page.evidence:
            if unit.kind == "text" or unit.id.endswith("#table_0"):
                continue
            rows += 1
            parts = search_text(unit).split(" | ")
            assert not unit.cells[0].raw or unit.cells[0].raw in search_text(unit), unit.id
            for cell in unit.cells[1:]:
                if cell.raw and cell.column_label:
                    values += 1
                    assert f"{cell.column_label}: {cell.raw}" in parts, cell.id
    assert (rows, values > 40_000) == (18_160 - 2_789, True)
