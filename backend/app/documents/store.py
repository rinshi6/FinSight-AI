"""Saves documents in the database and reads them back as the same evidence types.

Sentences are stored without their numbers, because the scanner finds the same ones in the
text again. Table cells are stored in full: their values also depend on the original table
and on the rest of the page.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy import Connection, RowMapping, delete, func, select, text

from app.core.database import copy_rows
from app.documents.tables import document, evidence_unit, table_cell
from app.ingestion.finqa import DatasetError
from app.normalization.numbers import NoValue, Number, find_numbers
from app.normalization.pages import CELL_SEPARATOR, EvidenceUnit, Page, TableCell
from app.retrieval.search_text import content_hash, search_text

FINQA = "finqa"
FINQA_ID = re.compile(r"(?P<ticker>[^/]+)/(?P<year>\d{4})/page_(?P<page>\d+)\.pdf")


@dataclass(frozen=True)
class Document:
    id: str
    source: str
    ticker: str
    fiscal_year: int  # the year in FinQA's ID
    page: int


@dataclass(frozen=True)
class DocumentPage:
    items: tuple[Document, ...]
    total: int  # of all matching documents, not only of these items


@dataclass(frozen=True)
class StoredDocument:
    document: Document
    evidence: tuple[EvidenceUnit, ...]


def save_documents(connection: Connection, pages: Iterable[Page]) -> None:
    """Replace every FinQA document. Documents from other sources stay.

    Nothing is final until the caller commits, so readers never see half of it.
    """
    documents: list[Sequence[Any]] = []
    units: list[Sequence[Any]] = []
    cells: list[Sequence[Any]] = []
    for page in pages:
        found = _describe(page.raw.document_id)
        documents.append((found.id, found.source, found.ticker, found.fiscal_year, found.page))
        for position, unit in enumerate(page.evidence):
            words = search_text(unit)
            place = (unit.id, found.id, position, unit.kind, unit.text)
            units.append((*place, words, content_hash(words)))
            cells += [_cell_row(unit.id, i, cell) for i, cell in enumerate(unit.cells)]

    connection.execute(delete(document).where(document.c.source == FINQA))  # and its evidence
    copy_rows(connection, document, documents)
    copy_rows(connection, evidence_unit, units)
    copy_rows(connection, table_cell, cells)
    # Without fresh statistics, PostgreSQL reads all cells to find those of one page.
    connection.execute(text("ANALYZE document, evidence_unit, table_cell"))


def list_documents(
    connection: Connection, *, ticker: str | None, fiscal_year: int | None, limit: int, offset: int
) -> DocumentPage:
    """One part of the list, in the order of the IDs, and how many documents match in all."""
    query = select(document)
    if ticker is not None:
        query = query.where(document.c.ticker == ticker)
    if fiscal_year is not None:
        query = query.where(document.c.fiscal_year == fiscal_year)
    total = connection.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = connection.execute(query.order_by(document.c.id).limit(limit).offset(offset))
    return DocumentPage(tuple(Document(**row._mapping) for row in rows), total)


def document_exists(connection: Connection, document_id: str) -> bool:
    query = select(document.c.id).where(document.c.id == document_id)
    return connection.execute(query).first() is not None


def get_document(connection: Connection, document_id: str) -> StoredDocument | None:
    found = connection.execute(select(document).where(document.c.id == document_id)).one_or_none()
    if found is None:
        return None

    units = connection.execute(
        select(evidence_unit)
        .where(evidence_unit.c.document_id == document_id)
        .order_by(evidence_unit.c.position)
    ).mappings()
    rows = connection.execute(
        select(table_cell)
        .join(evidence_unit)
        .where(evidence_unit.c.document_id == document_id)
        .order_by(table_cell.c.position)
    ).mappings()
    cells: defaultdict[str, list[TableCell]] = defaultdict(list)
    for row in rows:
        cells[row["evidence_unit_id"]].append(_read_cell(row))
    evidence = tuple(_read_unit(unit, tuple(cells[unit["id"]])) for unit in units)
    return StoredDocument(Document(**found._mapping), evidence)


def _describe(document_id: str) -> Document:
    match = FINQA_ID.fullmatch(document_id)
    if match is None:
        raise DatasetError(f"{document_id} does not look like TICKER/YEAR/page_N.pdf")
    return Document(document_id, FINQA, match["ticker"], int(match["year"]), int(match["page"]))


def _cell_row(unit_id: str, position: int, cell: TableCell) -> Sequence[Any]:
    """In the order of the table's columns."""
    place = (cell.id, unit_id, position, cell.row_label, cell.column_label, cell.raw)
    number = cell.value
    if number is None:
        return (*place, None, None, None, None, None, str(cell.no_value_reason))
    details = (number.is_percent, number.currency, number.unit_multiplier, number.unit_source)
    return (*place, number.value, *details, None)


def _read_cell(row: RowMapping) -> TableCell:
    value = None
    if row["value"] is not None:
        value = Number(
            raw=row["raw"],  # a cell has a value only if the whole cell is one number
            start=0,
            value=row["value"],
            is_percent=row["is_percent"],
            currency=row["currency"],
            unit_multiplier=row["unit_multiplier"],
            unit_source=row["unit_source"],
            may_be_dash=False,  # settled when the page was built
        )
    reason = row["no_value_reason"]
    return TableCell(
        id=row["id"],
        row_label=row["row_label"],
        column_label=row["column_label"],
        raw=row["raw"],
        value=value,
        no_value_reason=None if reason is None else NoValue(reason),
    )


def _read_unit(row: RowMapping, cells: tuple[TableCell, ...]) -> EvidenceUnit:
    numbers = _row_numbers(cells) if row["kind"] == "table_row" else find_numbers(row["text"])
    return EvidenceUnit(row["id"], row["kind"], row["text"], tuple(numbers), cells)


def _row_numbers(cells: tuple[TableCell, ...]) -> list[Number]:
    """The numbers of a row, placed where they stand in its text, as in build_page."""
    numbers: list[Number] = []
    offset = 0
    for cell in cells:
        if cell.value is not None:
            found = [cell.value]
        elif cell.no_value_reason in (NoValue.TEXT, NoValue.SEVERAL):
            found = find_numbers(cell.raw)
        else:
            found = []
        numbers += [replace(number, start=offset + number.start) for number in found]
        offset += len(cell.raw) + len(CELL_SEPARATOR)
    return numbers
