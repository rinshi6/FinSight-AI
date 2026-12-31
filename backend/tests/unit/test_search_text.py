"""The text that is searched: a row carries its headers, year, unit and label (AC-1, AC-6)."""

import pytest
from app.ingestion.finqa import RawPage
from app.normalization.pages import build_page
from app.retrieval.search_text import content_hash, search_text

DOC = "ACME/2020/page_1.pdf"
Rows = tuple[tuple[str, ...], ...]


def texts(table: Rows, *sentences: str) -> dict[str, str]:
    page = build_page(RawPage(DOC, sentences, (), table, table))
    return {unit.id.partition("#")[2]: search_text(unit) for unit in page.evidence}


def test_a_row_names_the_column_of_each_value() -> None:
    found = texts((("in millions", "2023", "2022"), ("revenue", "$ 650", "$ 500")))

    assert found["table_1"] == "in millions | revenue | 2023: $ 650 | 2022: $ 500"
    assert found["table_0"] == "in millions | 2023 | 2022"


def test_a_scale_from_the_text_above_is_added() -> None:
    table = (("", "2023"), ("revenue", "$ 650"))
    found = texts(table, "the following table shows sales ( in thousands ) :")

    assert found["table_1"] == "revenue | 2023: $ 650 | in thousands"


@pytest.mark.parametrize(
    ("table", "expected"),
    [
        ((("", "2023"), ("revenue", "$ 650")), "revenue | 2023: $ 650"),
        ((("", ""), ("revenue", "$ 650")), "revenue | $ 650"),
        ((("", "2023"), ("", "$ 650")), "2023: $ 650"),
        ((("", "2023", "2022"), ("revenue", "", "$ 5")), "revenue | 2022: $ 5"),
    ],
)
def test_what_the_page_does_not_say_is_left_out(table: Rows, expected: str) -> None:
    assert texts(table)["table_1"] == expected


def test_a_sentence_stays_as_it_is() -> None:
    assert texts((("", ""),), "costs fell by 5% .")["text_0"] == "costs fell by 5% ."


def test_equal_texts_share_one_hash() -> None:
    assert content_hash("a") == content_hash("a") != content_hash("b")
    assert len(content_hash("a")) == 64
