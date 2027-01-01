"""Tables are rebuilt from the places of the words, because a PDF does not mark them."""

from app.ingestion.pdf_tables import Layout, read_layout
from app.ingestion.pdf_words import open_pdf, rules_of, words_of
from pdf_maker import Draw, Put, make_pdf, right


def layout(*puts: Put | Draw) -> Layout:
    with open_pdf(make_pdf(puts)) as pdf:
        return read_layout(words_of(pdf[0]), rules_of(pdf[0]))


def row(y: float, label: str, *values: str, x: float = 50) -> list[Put]:
    edges = (400, 480)
    return [Put(x, y, label), *(right(e, y, v) for e, v in zip(edges, values, strict=False) if v)]


STATEMENT = [
    Put(50, 700, "(In millions)"),
    *(Put(x, 700, year) for x, year in ((378, "2024"), (458, "2023"))),
    *row(685, "Assets:"),
    *row(670, "Cash", "$ 29,943", "$ 29,965"),
    *row(655, "Other income, net", "(19,154)", "1.5"),
    *row(640, "Goodwill", "", "35"),
    *row(625, "Total assets", "364,980", "352,583"),
]


def test_a_table_without_lines_comes_back_cell_by_cell() -> None:
    assert layout(*STATEMENT).tables == (
        (
            ("(In millions)", "2024", "2023"),
            ("Assets:", "", ""),
            ("Cash", "$ 29,943", "$ 29,965"),
            ("Other income, net", "(19,154)", "1.5"),
            ("Goodwill", "", "35"),
            ("Total assets", "364,980", "352,583"),
        ),
    )


def test_a_dollar_sign_far_from_its_number_belongs_to_it() -> None:
    far = [Put(340, 610, "$"), Put(420, 610, "$"), *row(610, "Equity", "56,950", "62,146")]
    assert layout(*STATEMENT, *far).tables[0][-1] == ("Equity", "$ 56,950", "$ 62,146")


def test_a_header_over_two_columns_counts_for_both() -> None:
    table = layout(Put(380, 712, "Years ended June 30,"), *STATEMENT).tables[0]
    assert table[0] == ("(In millions)", "Years ended June 30, 2024", "Years ended June 30, 2023")


def test_a_drawn_line_shows_which_columns_a_header_covers() -> None:
    tax = Put(365, 712, "Tax")  # stands over the first column, close to the middle of both
    both = layout(tax, Draw(360, 482, 708), *STATEMENT).tables[0]
    first = layout(tax, Draw(360, 404, 708), *STATEMENT).tables[0]
    assert both[0] == ("(In millions)", "Tax 2024", "Tax 2023")
    assert first[0] == ("(In millions)", "Tax 2024", "2023")


def test_a_number_with_a_word_stays_in_its_column() -> None:
    table = layout(*STATEMENT, Put(50, 610, "Term"), Put(385, 610, "7 years")).tables[0]
    assert table[-1] == ("Term", "7 years", "")


def test_a_scale_between_header_and_numbers_belongs_to_the_whole_table() -> None:
    years = [Put(378, 715, "2024"), Put(458, 715, "2023"), Put(405, 700, "(In millions)")]
    rows = [p for i in range(3) for p in row(685 - 15 * i, f"Plan {i}", "3", "8")]
    assert layout(*years, *rows).tables[0][0] == ("(In millions)", "2024", "2023")


def test_a_header_wider_than_its_numbers_is_found() -> None:
    rows = [p for i in range(3) for p in row(685 - 15 * i, f"Plan {i}", "3", "8")]
    names = [Put(345, 700, "(In millions)"), Put(440, 700, "Price paid")]
    assert layout(*names, *rows).tables[0][0] == ("", "(In millions)", "Price paid")


def test_a_label_over_two_lines_is_one_label() -> None:
    table = layout(
        *STATEMENT,
        Put(50, 610, "Securities purchased"),
        *row(600, "under resale agreements", "5", "6", x=58),
    ).tables[0]
    assert table[-1] == ("Securities purchased under resale agreements", "5", "6")


def test_a_raised_note_mark_is_not_part_of_a_label_or_value() -> None:
    table = layout(
        *STATEMENT, *row(610, "Loans", "92", "83"), Put(76, 613, "(a)", 5), Put(404, 613, "(d)", 5)
    ).tables[0]
    assert table[-1] == ("Loans", "92", "83")


def test_two_text_columns_are_read_one_after_the_other() -> None:
    left = [
        Put(
            50, 700 - 12 * i, f"The left side says something and goes on to the end of its line {i}"
        )
        for i in range(12)
    ]
    other = [Put(320, 700 - 12 * i, f"The right side also has words {i}") for i in range(12)]
    lines = [line.text for line in layout(*left, *other).lines]
    assert lines == [p.text for p in (*left, *other)]


def test_a_table_beside_text_keeps_the_text_out_of_its_labels() -> None:
    text = [
        Put(50, 700 - 15 * i, f"Words on the left side that go on until the end of their line {i}")
        for i in range(12)
    ]
    intro = [
        Put(320, 700, "The table shows the interest"),
        Put(320, 688, "income of the last years:"),
    ]
    values = [
        p
        for i in range(8)
        for p in (Put(320, 655 - 15 * i, f"Loans {chr(65 + i)}"), right(500, 655 - 15 * i, "92"),
                  right(560, 655 - 15 * i, "83"))
    ]  # fmt: skip
    years = [Put(480, 670, "2024"), Put(540, 670, "2023")]
    (table,) = layout(*text, *intro, *years, *values).tables
    assert table[0] == ("", "2024", "2023")
    assert table[1] == ("Loans A", "92", "83")


def test_a_new_row_of_years_starts_a_new_table() -> None:
    below = [Put(378, 600, "2022"), Put(458, 600, "2021")]
    rows = [p for i in range(3) for p in row(585 - 15 * i, f"Tax {i}", "7", "8")]
    first, second = layout(*STATEMENT, *below, *rows).tables
    assert first[-1][0] == "Total assets"
    assert second[0] == ("", "2022", "2021")


def test_numbers_in_a_paragraph_are_no_table() -> None:
    text = [Put(50, 700 - 12 * i, f"In {2020 + i} we sold 5 and bought 1{i}") for i in range(6)]
    found = layout(*text)
    assert found.tables == ()
    assert len(found.lines) == 6
