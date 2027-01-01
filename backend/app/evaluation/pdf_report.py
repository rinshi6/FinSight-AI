"""Compares tables read from a PDF with tables that were checked by hand against the page."""

import json
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from app.ingestion.pdf_tables import Table, read_layout
from app.ingestion.pdf_words import open_pdf, rules_of, words_of


@dataclass(frozen=True)
class Report:
    """A company's report. The file belongs to the company, so only its address is stored."""

    name: str
    company: str
    url: str
    sha256: str


@dataclass(frozen=True)
class Expected:
    group: str  # "development" or "held-out"
    report: str
    page: int  # the first page is 1
    table: Table


@dataclass(frozen=True)
class Score:
    cells: int  # value cells that the page shows
    right: int  # with the right value, row label and column header
    values_only: int  # the value is right, but a label or header is not
    extra: int  # cells in the same table that the page does not show


def load_expected(folder: Path) -> tuple[dict[str, Report], list[Expected]]:
    reports = json.loads((folder / "reports.json").read_text(encoding="utf-8"))
    tables = [
        Expected(data["group"], data["report"], data["page"], tuple(map(tuple, data["rows"])))
        for path in sorted(folder.glob("*-*.json"))
        for data in [json.loads(path.read_text(encoding="utf-8"))]
    ]
    return {r["name"]: Report(**r) for r in reports}, tables


def compare(expected: Table, found: Iterable[Table]) -> Score:
    """Score the table of the page that fits best."""
    wanted = _cells(expected)
    values = Counter(value for _, _, value in wanted.elements())
    best = Score(wanted.total(), 0, 0, 0)
    for table in found:
        cells = _cells(table)
        right = (wanted & cells).total()
        read = (values & Counter(value for _, _, value in cells.elements())).total()
        score = Score(wanted.total(), right, read - right, cells.total() - read)
        best = max(best, score, key=lambda s: (s.right, s.values_only))
    return best


def _cells(table: Table) -> Counter[tuple[str, str, str]]:
    headers = table[0]
    return Counter(
        (_plain(row[0]), _plain(header), _plain(value))
        for row in table[1:]
        for header, value in zip(headers[1:], row[1:], strict=True)
        if value
    )


def _plain(text: str) -> str:
    """Spaces are not part of what a page says, so "3.1 %" equals "3.1%"."""
    return re.sub(r"\s", "", text)


def tables_on(pdf: Path, page: int) -> tuple[Table, ...]:
    with open_pdf(pdf.read_bytes()) as document:
        return read_layout(words_of(document[page - 1]), rules_of(document[page - 1])).tables
