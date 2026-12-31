"""The database gives back exactly what the files contain, for every page (AC-6)."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from app.documents.store import get_document, save_documents
from app.normalization.pages import Page
from sqlalchemy import Engine

pytestmark = [pytest.mark.dataset, pytest.mark.integration]


@pytest.fixture(scope="module", autouse=True)
def loaded(database: Engine, pages: list[Page]) -> None:
    with database.begin() as connection:
        save_documents(connection, pages)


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
