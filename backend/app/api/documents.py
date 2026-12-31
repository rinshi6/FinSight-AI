"""GET /documents and GET /documents/{id}: what is stored, and where each value came from.

The response models are an allowlist. A new column stays out until it is added here.
"""

from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Path, Query, Request
from pydantic import BaseModel, PlainSerializer

from app.core.errors import ApiError, ErrorResponse
from app.documents.store import Document, get_document, list_documents
from app.normalization.pages import EvidenceUnit, TableCell

# As text, so that no client rounds it. "f" writes 0.0000001 and never 1E-7.
ExactNumber = Annotated[Decimal, PlainSerializer(lambda value: format(value, "f"), str)]

# PostgreSQL cannot store the character with code zero, so a query with it would fail.
WITHOUT_NUL = r"^[^\x00]+$"

router = APIRouter(responses={422: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})


class DocumentOut(BaseModel):
    id: str
    source: str
    ticker: str
    fiscal_year: int
    page: int


class DocumentListOut(BaseModel):
    items: list[DocumentOut]
    total: int
    limit: int
    offset: int


class CellOut(BaseModel):
    id: str
    row_label: str
    column_label: str
    raw: str
    value: ExactNumber | None
    is_percent: bool | None
    currency: str | None
    unit_multiplier: ExactNumber | None
    unit_source: str | None
    no_value_reason: str | None


class EvidenceOut(BaseModel):
    id: str
    kind: Literal["text", "table_row"]
    text: str
    cells: list[CellOut]


class DocumentDetailOut(DocumentOut):
    evidence: list[EvidenceOut]


@router.get("/documents")
def read_documents(
    request: Request,
    ticker: Annotated[str | None, Query(max_length=20, pattern=WITHOUT_NUL)] = None,
    fiscal_year: Annotated[int | None, Query(ge=1900, le=2100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=1_000_000_000)] = 0,
) -> DocumentListOut:
    """List documents in the order of their IDs."""
    with request.app.state.engine.connect() as connection:
        page = list_documents(
            connection, ticker=ticker, fiscal_year=fiscal_year, limit=limit, offset=offset
        )
    items = [DocumentOut(**_fields(document)) for document in page.items]
    return DocumentListOut(items=items, total=page.total, limit=limit, offset=offset)


# "path" lets the ID contain slashes, as in ADI/2009/page_49.pdf.
@router.get("/documents/{document_id:path}", responses={404: {"model": ErrorResponse}})
def read_document(
    request: Request, document_id: Annotated[str, Path(max_length=200, pattern=WITHOUT_NUL)]
) -> DocumentDetailOut:
    """Return one document with its sentences and table rows, in the order of the page."""
    with request.app.state.engine.connect() as connection:
        stored = get_document(connection, document_id)
    if stored is None:
        raise ApiError(404, "document_not_found", "There is no document with this ID.")
    evidence = [_evidence(unit) for unit in stored.evidence]
    return DocumentDetailOut(**_fields(stored.document), evidence=evidence)


def _fields(document: Document) -> dict[str, Any]:
    return {name: getattr(document, name) for name in DocumentOut.model_fields}


def _evidence(unit: EvidenceUnit) -> EvidenceOut:
    cells = [_cell(cell) for cell in unit.cells]
    return EvidenceOut(id=unit.id, kind=unit.kind, text=unit.text, cells=cells)


def _cell(cell: TableCell) -> CellOut:
    number = cell.value
    return CellOut(
        id=cell.id,
        row_label=cell.row_label,
        column_label=cell.column_label,
        raw=cell.raw,
        value=number.value if number else None,
        is_percent=number.is_percent if number else None,
        currency=number.currency if number else None,
        unit_multiplier=number.unit_multiplier if number else None,
        unit_source=number.unit_source if number else None,
        no_value_reason=cell.no_value_reason,
    )
