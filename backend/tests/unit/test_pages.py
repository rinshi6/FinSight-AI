"""Evidence IDs, damaged dashes and scales on invented pages (AC-9, AC-10)."""

from decimal import Decimal

import pytest
from app.ingestion.finqa import RawPage
from app.normalization.numbers import NoValue
from app.normalization.pages import Page, TableCell, build_page

DOC = "ACME/2020/page_1.pdf"
Rows = list[list[str]]


def page(
    table: Rows,
    table_ori: Rows | None = None,
    pre_text: tuple[str, ...] = (),
    post_text: tuple[str, ...] = (),
) -> Page:
    def freeze(rows: Rows) -> tuple[tuple[str, ...], ...]:
        return tuple(tuple(row) for row in rows)

    return build_page(RawPage(DOC, pre_text, post_text, freeze(table), freeze(table_ori or table)))


def cell(built: Page, row: int, column: int) -> TableCell:
    [found] = [
        cell
        for unit in built.evidence
        for cell in unit.cells
        if cell.id == f"{DOC}#table_{row}_c{column}"
    ]
    return found


def scale(built: Page, row: int, column: int) -> tuple[int | None, str | None]:
    value = cell(built, row, column).value
    assert value is not None
    multiplier = None if value.unit_multiplier is None else int(value.unit_multiplier)
    return multiplier, value.unit_source and value.unit_source.removeprefix(f"{DOC}#")


def test_filler_text_does_not_change_ids() -> None:
    built = page([["", "2020"]], pre_text=("sales rose .", ".", " "), post_text=("see note 5 .",))

    assert [(unit.id, unit.kind, unit.text) for unit in built.evidence] == [
        (f"{DOC}#text_0", "text", "sales rose ."),
        (f"{DOC}#table_0", "table_row", " | 2020"),
        (f"{DOC}#text_3", "text", "see note 5 ."),
    ]


def test_cell_knows_its_labels() -> None:
    built = page([["( in usd )", "2019", "2020"], ["sales", "$ 5", "$ 7"]])

    found = cell(built, 1, 2)
    assert (found.row_label, found.column_label, found.raw) == ("sales", "2020", "$ 7")
    assert found.value is not None
    assert found.value.value == 7
    assert found.no_value_reason is None


def test_original_table_tells_a_dash_from_a_number() -> None:
    built = page(
        [["", "a", "b", "c"], ["sales", "2014", "$ 2014", "$ 2013"]],
        [["", "a", "b", "c"], ["Sales", "\u2014", "$2,014", "$ \u2013"]],
    )

    assert cell(built, 1, 1).value is None
    assert cell(built, 1, 1).no_value_reason is NoValue.DASH
    number = cell(built, 1, 2).value
    assert number is not None
    assert number.value == 2014
    assert not number.may_be_dash
    assert cell(built, 1, 3).no_value_reason is NoValue.DASH


def test_original_with_other_digits_is_unclear() -> None:
    built = page(
        [["", "a"], ["rate", "20143.28% ( 20143.28 % )"]], [["", "a"], ["Rate", "\u20143.28%"]]
    )

    assert cell(built, 1, 1).no_value_reason is NoValue.UNCLEAR


def test_tables_that_do_not_line_up_are_matched_by_digits() -> None:
    built = page(
        [["", "a", "b"], ["sales", "2014", "$ 17"], ["costs", "2014", "$ 2014"]],
        [["", "a", "b"], ["Only in the original"], ["Sales", "\u2014", "$17"], ["Costs", "9", "8"]],
    )

    assert cell(built, 1, 1).no_value_reason is NoValue.DASH
    # The second row could be either original row, and they disagree.
    assert cell(built, 2, 1).no_value_reason is NoValue.UNCLEAR


def test_row_numbers_match_the_cells() -> None:
    built = page(
        [["", "a", "b", "c"], ["loss in 2012", "( 26 )", "2014", "1 - 3"]],
        [["", "a", "b", "c"], ["Loss in 2012", "(26)", "\u2014", "1-3"]],
    )

    row = built.evidence[1]
    assert row.text == "loss in 2012 | ( 26 ) | 2014 | 1 - 3"
    assert [int(number.value) for number in row.numbers] == [2012, -26, 1, 3]
    for number in row.numbers:
        assert row.text[number.start :].startswith(number.raw)


@pytest.mark.parametrize(
    "header", ["( in millions )", "$ in millions", "millions of dollars", "( millions )"]
)
def test_scale_in_the_first_header_cell_covers_the_table(header: str) -> None:
    built = page([[header, "2020"], ["sales", "$ 5"]])

    assert scale(built, 1, 1) == (10**6, "table_0")


def test_scale_in_a_column_title_covers_that_column_only() -> None:
    built = page([["", "shares ( in thousands )", "price"], ["2020", "12", "$ 40"]])

    assert scale(built, 1, 1) == (10**3, "table_0")
    assert scale(built, 1, 2) == (None, None)


def test_scale_in_a_row_label_beats_the_header() -> None:
    built = page([["( in millions )", "2020"], ["assets ( in billions of dollars )", "9"]])

    assert scale(built, 1, 1) == (10**9, "table_1")


def test_row_and_column_that_disagree_give_no_scale() -> None:
    built = page([["", "total ( in millions )"], ["tonnes ( thousands )", "9"]])

    assert scale(built, 1, 1) == (None, None)


def test_scale_written_in_the_cell_wins() -> None:
    built = page([["( in millions )", "2020"], ["debt", "$ 1.2 billion"]])

    assert scale(built, 1, 1) == (10**9, "table_1")


@pytest.mark.parametrize(
    "label",
    [
        "earnings per share",
        "average shares",
        "debt ratio",
        "tax rate",
        "number of stores",
        "days of supply",
    ],
)
def test_labels_that_are_rarely_scaled_give_no_scale(label: str) -> None:
    built = page([["( in millions )", "2020"], [label, "5"]])

    assert scale(built, 1, 1) == (None, None)


def test_percentages_have_no_scale() -> None:
    built = page([["( in millions )", "2020"], ["growth", "5% ( 5 % )"]])

    assert scale(built, 1, 1) == (None, None)


def test_change_in_percent_has_no_scale() -> None:
    """The row is in billions, but this column is not."""
    built = page(
        [["", "2020", "% (  % ) change"], ["assets ( in billions )", "$ 80", "-16 ( 16 )"]]
    )

    assert scale(built, 1, 1) == (10**9, "table_1")
    assert scale(built, 1, 2) == (None, None)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("2037", (None, None)), ("$ 2037", (10**3, "table_0")), ("2137", (10**3, "table_0"))],
)
def test_number_that_may_be_a_year_has_no_scale(
    raw: str, expected: tuple[int | None, str | None]
) -> None:
    built = page([["( in thousands )", "maturity"], ["trust", raw]])

    assert scale(built, 1, 1) == expected


def test_scale_with_an_exception_is_not_used() -> None:
    built = page([["( in millions except per share amounts )", "2020"], ["sales", "5"]])

    assert scale(built, 1, 1) == (None, None)


def test_scale_can_come_from_the_text_just_before_the_table() -> None:
    text = ("sales were as follows ( in thousands ) :", ".")
    built = page([["", "2020"], ["sales", "5"]], pre_text=text)

    assert scale(built, 1, 1) == (10**3, "text_0")


@pytest.mark.parametrize(
    "text",
    [
        ("assets ( in millions ) :", "one .", "two .", "three ."),  # too far away
        ("assets ( in millions ) :", "debt ( in thousands ) :"),  # two answers
        ("shares ( in thousands ) fair value ( per share ) .",),  # not the whole table
        ("we serve millions of customers .",),  # not a scale
        ("sales rose by $ 5 million .",),
    ],
)
def test_text_that_does_not_settle_the_scale(text: tuple[str, ...]) -> None:
    built = page([["", "2020"], ["sales", "5"]], pre_text=text)

    assert scale(built, 1, 1) == (None, None)


def test_values_stay_exact() -> None:
    value = cell(page([["", "a"], ["rate", "23.6% ( 23.6 % )"]]), 1, 1).value

    assert value is not None
    assert value.value == Decimal("0.236")
