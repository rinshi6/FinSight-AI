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


def test_a_header_further_up_still_belongs_to_the_table() -> None:
    rows = [p for i in range(3) for p in row(670 - 15 * i, f"Plan {i}", "3", "8")]
    years = [Put(50, 698, "NOK million"), Put(380, 698, "2024"), Put(460, 698, "2023")]
    assert layout(*years, *rows).tables[0][0] == ("NOK million", "2024", "2023")


def test_a_range_is_one_value() -> None:
    table = layout(*STATEMENT, *row(610, "Rate", "31%-67%", "0.1-2.0")).tables[0]
    assert table[-1] == ("Rate", "31%-67%", "0.1-2.0")


def test_a_space_between_thousands_does_not_cut_a_number() -> None:
    table = layout(*STATEMENT, *row(610, "Rent", "1 160 522", "789 798")).tables[0]
    assert table[-1] == ("Rent", "1 160 522", "789 798")


def test_several_note_marks_are_left_out() -> None:
    marks = [Put(76, 613, "(a),", 5), Put(88, 613, "(b)", 5)]
    table = layout(*STATEMENT, *row(610, "Loans", "92", "83"), *marks).tables[0]
    assert [line[0] for line in table[-2:]] == ["Total assets", "Loans"]


def test_one_row_under_a_row_of_years_is_a_table() -> None:
    years = [right(200 + 60 * i, 700, str(2016 + i)) for i in range(4)]
    values = [right(200 + 60 * i, 685, f"0.{i + 1}") for i in range(4)]
    assert layout(Put(50, 685, "Dividend"), *years, *values).tables == (
        (("", "2016", "2017", "2018", "2019"), ("Dividend", "0.1", "0.2", "0.3", "0.4")),
    )


def test_the_upper_line_of_a_header_covers_the_same_columns_as_the_lower() -> None:
    upper = [Put(395, 724, "Twelve months"), Put(392, 714, "ended June 30,")]
    table = layout(*upper, Draw(360, 482, 711), *STATEMENT).tables[0]
    assert table[0][1:] == (
        "Twelve months ended June 30, 2024",
        "Twelve months ended June 30, 2023",
    )


def test_years_over_pairs_of_columns_count_for_both() -> None:
    years = [Put(330, 700, "2024"), Put(450, 700, "2023")]
    edges = (320, 370, 440, 490)
    rows = [
        p
        for i in range(3)
        for p in (Put(50, 685 - 15 * i, f"Tax {i}"), *(right(e, 685 - 15 * i, "7") for e in edges))
    ]
    table = layout(*years, *rows, Draw(50, 500, 696)).tables[0]
    assert table[0] == ("", "2024", "2024", "2023", "2023")


def test_a_long_section_name_is_not_a_title() -> None:
    years = [p for p in STATEMENT if p.y == 700]
    rows = [p for p in STATEMENT if p.y < 680]
    name = Put(50, 685, "INTANGIBLE ASSETS WITH DETERMINABLE LIVES AND OTHER ASSETS", 9)
    assert layout(*years, name, *rows).tables[0][0] == ("(In millions)", "2024", "2023")


def test_a_row_without_wide_gaps_is_still_a_row() -> None:
    edges = (211, 244, 277, 310)
    rows = [
        p
        for i in range(3)
        for p in (
            Put(50, 685 - 15 * i, f"Balance at December 31, 202{i}"),
            *(right(e, 685 - 15 * i, "35,175") for e in edges),
        )
    ]
    assert layout(*rows).tables[0][1] == ("Balance at December 31, 2020", *["35,175"] * 4)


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


def test_titles_in_the_middle_of_the_page_are_no_second_text_column() -> None:
    titles = [Put(232, 780 - 10 * i, "Changes in equity") for i in range(6)]
    names = [f"Transactions with other owners {x}" for x in "ABCD"]
    names[2] = "Balance at the end of the year, for all holders"
    rows = [
        put
        for i, name in enumerate(names)
        for put in (Put(50, 700 - 12 * i, name), right(290, 700 - 12 * i, "12,345,678"),
                    right(480, 700 - 12 * i, "35"))
    ]  # fmt: skip
    (table,) = layout(*titles, *rows).tables
    assert [line[0] for line in table[1:]] == names


def test_words_between_label_and_numbers_are_a_column() -> None:
    names = [
        Put(200, 700, "Interest"),
        *(Put(x, 700, y) for x, y in ((378, "2026"), (458, "2025"))),
    ]
    notes = [
        put
        for i, paid in enumerate(("Quarterly", "Yearly", "%"))
        for put in (
            *row(685 - 15 * i, f"Notes {chr(65 + i)}", "3", "8"),
            Put(200, 685 - 15 * i, paid),
        )
    ]
    # A word of this label starts right at the place of the column.
    label = "Total in all parts, payable until July"
    total = [*row(640, "", "9", "24"), Put(98, 640, label)]
    assert layout(*names, *notes, *total).tables == (
        (
            ("", "Interest", "2026", "2025"),
            ("Notes A", "Quarterly", "3", "8"),
            ("Notes B", "Yearly", "3", "8"),
            ("Notes C", "%", "3", "8"),
            (label, "", "9", "24"),
        ),
    )


def test_years_beside_a_title_of_two_lines_are_found() -> None:
    title = [Put(50, 729, "Well costs"), Put(50, 723, "(millions of dollars)", size=6.5)]
    years = [Put(378, 727, "2024", size=6.5), Put(458, 727, "2023", size=6.5)]
    rows = [p for i in range(3) for p in row(700 - 12 * i, f"Plan {i}", "3", "8")]
    assert layout(*title, *years, *rows).tables[0][0][1:] == ("2024", "2023")


def test_a_number_beside_large_text_is_no_note_mark() -> None:
    large = Put(20, 667, "S", size=30)
    assert layout(large, *row(672, "Sales", "(70)", "(21)"), *STATEMENT[6:]).tables[0][1][1:] == (
        "(70)",
        "(21)",
    )


def test_a_label_above_and_below_its_numbers_is_one_label() -> None:
    last = [Put(50, 613, "Production"), *row(610, "", "7", "8"), Put(50, 607, "(barrels)", size=7)]
    assert layout(*STATEMENT, *last).tables[0][-1] == ("Production (barrels)", "7", "8")


def test_lines_in_an_embedded_drawing_are_at_their_place_on_the_page() -> None:
    with open_pdf(make_pdf([Draw(360, 404, 708)], in_form=True)) as pdf:
        (rule,) = rules_of(pdf[0])
    assert (round(rule.x0), round(rule.x1), rule.y) == (360, 404, 708)


def test_the_page_number_is_no_row() -> None:
    foot = [Put(50, 595, "See the notes."), Put(260, 585, "58")]
    (table,) = layout(*STATEMENT, *foot).tables
    assert table[-1] == ("Total assets", "364,980", "352,583")


def test_spaces_without_width_do_not_cut_a_number() -> None:
    spaced = [Put(50, 610, "W e l l s", space=-2.5), Put(385, 610, "5 3 3", space=-3.1)]
    assert layout(*STATEMENT, *spaced, right(480, 610, "4")).tables[0][-1] == ("Wells", "533", "4")


def test_several_headers_far_above_the_first_section_are_found() -> None:
    names = [Put(380, 725, "Gross", size=6.5), Put(460, 725, "Net", size=6.5)]
    rows = [p for i in range(3) for p in row(690 - 12 * i, f"Plan {i}", "3", "8")]
    (table,) = layout(*names, Put(50, 702, "Subsidiaries"), *rows).tables
    assert table[:2] == (("", "Gross", "Net"), ("Subsidiaries", "", ""))


def test_a_range_of_years_is_a_header() -> None:
    years = [Put(378, 700, "2030"), Put(438, 700, "2031-2035")]
    rows = [p for i in range(3) for p in row(685 - 15 * i, f"Plan {i}", "30", "88")]
    (table,) = layout(*years, *rows).tables
    assert table[:2] == (("", "2030", "2031-2035"), ("Plan 0", "30", "88"))


def test_a_header_that_touches_the_next_one_does_not_hide_the_others() -> None:
    names = [Put(300, 700, "Shares"), Put(390, 700, "Treasury shares, Total")]
    rows = [
        put
        for i in range(3)
        for put in (*row(685 - 15 * i, f"Plan {i}", "3", "8"), right(325, 685 - 15 * i, "4"))
    ]
    (table,) = layout(*names, *rows, Draw(50, 482, 682)).tables
    assert table[0][1] == "Shares"
