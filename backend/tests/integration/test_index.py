"""The embedding index: each text is paid for once, also after a reload (AC-2, AC-7)."""

from collections.abc import Sequence
from decimal import Decimal
from typing import Any

import pytest
from app.core.database import APP_LOGIN
from app.documents.store import save_documents
from app.ingestion.finqa import DatasetError, RawPage
from app.llm.gateway import Budget, BudgetExceeded, CallRecord, Embedded, Outcome
from app.normalization.pages import Page, build_page
from app.retrieval import index
from sqlalchemy import Engine, text

pytestmark = pytest.mark.integration
MODEL = "planned-embedder"


def page(number: int, *sentences: str) -> Page:
    table = (("", "2020"), ("sales", "5"))
    return build_page(RawPage(f"ACME/2020/page_{number}.pdf", sentences, (), table, table))


PAGES = [page(1, "costs fell .", "the same ."), page(2, "costs rose .", "the same .")]
DIFFERENT = 5  # three kinds of sentence, the header and the row, which are equal on both pages


class PlannedEmbedder:
    embedding_model = MODEL

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.fail_after = 10**9

    def embed(self, texts: Sequence[str], budget: Budget, *, keep: bool = True) -> Embedded:
        assert not keep  # the database is the store
        budget.reserve(Decimal("0.001"))
        failed = len(self.asked) >= self.fail_after
        outcome = Outcome.ERROR if failed else Outcome.OK
        price = Decimal("0.001")
        record = CallRecord(
            MODEL, "embedding", outcome, 1, False, 7, 0, 0, 0, price, price, 5, 5, error=None
        )
        if failed:
            return Embedded(None, record)
        self.asked += texts
        return Embedded([[float(len(each)), *[1.0] * 1535] for each in texts], record)


@pytest.fixture(autouse=True)
def fresh(database: Engine) -> None:
    with database.begin() as connection:
        connection.execute(text("TRUNCATE document, embedding, llm_call CASCADE"))
        save_documents(connection, PAGES)


def count(database: Engine, table: str = "embedding") -> Any:
    with database.connect() as connection:
        return connection.scalar(text(f"SELECT count(*) FROM {table}"))  # noqa: S608 - fixed names


def build(database: Engine, embedder: PlannedEmbedder, limit: str = "1") -> index.Built:
    return index.build(database, embedder, Budget(Decimal(limit)))


def test_equal_texts_are_embedded_once(database: Engine) -> None:
    embedder = PlannedEmbedder()
    built = build(database, embedder)

    assert (built.texts, built.failed) == (DIFFERENT, 0)
    assert len(embedder.asked) == len(set(embedder.asked)) == count(database) == DIFFERENT
    assert built.cost_usd == Decimal("0.001")
    assert count(database, "llm_call WHERE query_id IS NULL AND input_tokens = 7") == 1


def test_a_second_build_and_a_reload_cost_nothing(database: Engine) -> None:
    build(database, PlannedEmbedder())
    with database.begin() as connection:
        save_documents(connection, PAGES)
    embedder = PlannedEmbedder()

    assert build(database, embedder).texts == 0
    assert embedder.asked == []
    assert count(database) == DIFFERENT


def test_only_a_new_text_is_embedded(database: Engine) -> None:
    build(database, PlannedEmbedder())
    with database.begin() as connection:
        save_documents(connection, [*PAGES, page(3, "a new sentence .", "the same .")])
    embedder = PlannedEmbedder()
    build(database, embedder)

    assert embedder.asked == ["a new sentence ."]


def test_another_model_gets_its_own_embeddings(database: Engine) -> None:
    build(database, PlannedEmbedder())
    other = PlannedEmbedder()
    other.embedding_model = "another-model"

    assert build(database, other).texts == DIFFERENT
    assert count(database) == 2 * DIFFERENT


def test_an_interrupted_build_continues(database: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(index, "MAX_TEXTS", 2)
    monkeypatch.setattr(index, "PARALLEL", 1)
    first = PlannedEmbedder()
    first.fail_after = 2
    built = build(database, first)
    assert (built.failed, count(database)) == (3, 2)

    second = PlannedEmbedder()
    assert build(database, second).failed == 0
    assert len(second.asked) == 3
    assert not set(first.asked) & set(second.asked)


def test_a_build_stops_at_its_budget(database: Engine) -> None:
    with pytest.raises(BudgetExceeded):
        build(database, PlannedEmbedder(), limit="0.0001")
    assert count(database) == 0


def test_units_from_before_the_upgrade_must_be_loaded_again(database: Engine) -> None:
    with database.begin() as connection:
        connection.execute(text("UPDATE evidence_unit SET search_text = NULL, content_hash = NULL"))
    with pytest.raises(DatasetError, match=r"database\.py load"):
        build(database, PlannedEmbedder())


def test_batches_respect_both_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(index, "MAX_TEXTS", 3)
    monkeypatch.setattr(index, "MAX_BYTES", 10)
    given = [("h", each) for each in ("aaaa", "bbbb", "cccc", "d", "e", "f", "gggggggggggg")]

    sizes = [[each for _, each in batch] for batch in index.batches(given)]
    assert sizes == [["aaaa", "bbbb"], ["cccc", "d", "e"], ["f"], ["gggggggggggg"]]


def test_the_api_reads_embeddings_and_cannot_change_them(database: Engine) -> None:
    query = text(
        "SELECT has_table_privilege(:login, 'embedding', 'SELECT'), "
        "has_table_privilege(:login, 'embedding', 'INSERT, UPDATE, DELETE, TRUNCATE')"
    )
    with database.connect() as connection:
        assert tuple(connection.execute(query, {"login": APP_LOGIN}).one()) == (True, False)
