"""What is saved comes back equal, exact decimals and reasons included (AC-6)."""

from decimal import Decimal

import pytest
from app.documents.store import Document, get_document, save_documents
from app.ingestion.finqa import DatasetError, RawPage
from app.normalization.pages import Page, build_page
from sqlalchemy import Engine, text

pytestmark = pytest.mark.integration

ID = "EXMP/2023/page_10.pdf"


def page(document_id: str = ID, revenue: str = "$ 650.10") -> Page:
    """More than ten rows and columns, a scale, a percentage, a dash, a range and an empty cell."""
    narrow = (
        ("( in millions )", "2023", "change"),
        ("revenue", revenue, "23.60% ( 23.60 % )"),
        ("other income", "2014", "0.22% - 0.23%"),
        ("", "", "n/a"),
        *((f"item {i}", f"{i},000", "-1.5% ( 1.5 % )") for i in range(10)),
    )
    # By ID, table_1_c10 would come before table_1_c2.
    table = tuple((*row, *(str(j) for j in range(9))) for row in narrow)
    damaged = ("other income", "\u2014", "0.22% - 0.23%", *table[2][3:])
    raw = RawPage(
        document_id=document_id,
        pre_text=("revenue grew 23.6% to $ 650.10 million .", ".", "it was 'good' \\ and\tnew ."),
        post_text=("see note 14 .",),
        table=table,
        table_ori=(*table[:2], damaged, *table[3:]),
    )
    return build_page(raw)


def save(engine: Engine, *pages: Page) -> None:
    with engine.begin() as connection:
        save_documents(connection, pages)


def test_a_page_comes_back_equal(database: Engine, app_engine: Engine) -> None:
    saved = page()
    cells = [cell for unit in saved.evidence for cell in unit.cells]
    # The page must contain the cases that this test is about.
    assert any(cell.value and cell.value.is_percent for cell in cells)
    assert any(cell.value and cell.value.unit_source for cell in cells)
    assert {"dash", "several numbers", "empty", "text"} <= {cell.no_value_reason for cell in cells}

    save(database, saved)
    with app_engine.connect() as connection:  # read as the API does
        stored = get_document(connection, ID)

    assert stored is not None
    assert stored.document == Document(ID, "finqa", "EXMP", 2023, 10)
    assert stored.evidence == saved.evidence


def test_decimals_keep_every_digit(database: Engine, app_engine: Engine) -> None:
    """Decimal("650.10") equals Decimal("650.1"), so comparing pages would not notice."""
    save(database, page())
    with app_engine.connect() as connection:
        stored = get_document(connection, ID)

    assert stored is not None
    values = {c.id: c.value.value for u in stored.evidence for c in u.cells if c.value}
    assert str(values[f"{ID}#table_1_c1"]) == "650.10"
    assert values[f"{ID}#table_1_c2"] == Decimal("0.236")


def test_unknown_document_is_none(app_engine: Engine) -> None:
    with app_engine.connect() as connection:
        assert get_document(connection, "EXMP/2023/page_99.pdf") is None


def test_saving_again_replaces_finqa_and_nothing_else(database: Engine, app_engine: Engine) -> None:
    save(database, page(), page("OLD/2001/page_1.pdf"))
    with database.begin() as connection:
        connection.execute(
            text("INSERT INTO document VALUES ('upload-1', 'upload', 'EXMP', 2024, 1)")
        )

    changed = page(revenue="$ 700")
    save(database, changed)

    with app_engine.connect() as connection:
        ids = connection.scalars(text("SELECT id FROM document ORDER BY id")).all()
        stored = get_document(connection, ID)
    assert ids == [ID, "upload-1"]
    assert stored is not None
    assert stored.evidence == changed.evidence


def test_an_unexpected_id_is_refused(database: Engine) -> None:
    """The ticker, year and page come from the ID, so a wrong guess would go unnoticed."""
    with pytest.raises(DatasetError, match="page_ten"):
        save(database, page("EXMP/2023/page_ten.pdf"))
