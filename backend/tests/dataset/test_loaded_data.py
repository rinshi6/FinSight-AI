"""The database gives back exactly what the files contain, for every page (AC-5, AC-6)."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from app.documents.store import get_document
from app.normalization.pages import Page
from database import load
from sqlalchemy import Engine, text

pytestmark = [pytest.mark.dataset, pytest.mark.integration]

PROCESSED = Path(__file__).resolve().parents[3] / "data" / "processed"
ROWS = {
    "document": 2_789,
    "evidence_unit": 80_935,
    "table_cell": 67_258,
    "eval.question": 9_200,
    "eval.label": 7_134,
}


@pytest.fixture(scope="module", autouse=True)
def loaded(database: Engine) -> None:
    load(database, PROCESSED)


def fingerprints(engine: Engine) -> dict[str, list[Any]]:
    """The number of rows in each table, and one checksum over all of them."""
    query = "SELECT count(*), md5(string_agg(t::text, chr(10) ORDER BY t::text)) FROM {} t"
    with engine.connect() as connection:
        return {table: list(connection.execute(text(query.format(table))).one()) for table in ROWS}


def test_every_row_is_loaded_and_loading_again_changes_nothing(database: Engine) -> None:
    first = fingerprints(database)
    load(database, PROCESSED)

    assert {table: count for table, (count, _) in first.items()} == ROWS
    assert fingerprints(database) == first


def test_labels_of_train_and_dev_only(database: Engine) -> None:
    query = text(
        "SELECT q.split, count(*), count(l.question_key) "
        "FROM eval.question q LEFT JOIN eval.label l ON l.question_key = q.key GROUP BY q.split"
    )
    with database.connect() as connection:
        found = {split: counts for split, *counts in connection.execute(query)}

    assert found == {
        "train": [6_251, 6_251],
        "dev": [883, 883],
        "test": [1_147, 0],
        "private_test": [919, 0],
    }


def test_every_page_comes_back_equal(app_engine: Engine, pages: list[Page]) -> None:
    def is_equal(page: Page) -> bool:
        with app_engine.connect() as connection:
            stored = get_document(connection, page.raw.document_id)
        # As text, because Decimal("1.50") == Decimal("1.5") and a lost digit would pass.
        return stored is not None and repr(stored.evidence) == repr(page.evidence)

    # Several at once, because most of the time goes into waiting for the database.
    with ThreadPoolExecutor(5) as pool:
        equal = list(pool.map(is_equal, pages))

    assert len(equal) == 2789
    assert [page.raw.document_id for page, same in zip(pages, equal, strict=True) if not same] == []
