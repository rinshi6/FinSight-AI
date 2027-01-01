"""A cell only counts when its value, its row label and its column header are right."""

from app.evaluation.pdf_report import Score, compare

PAGE = (("", "2024", "2023"), ("Cash", "$ 5", "7"), ("Debt", "—", ""))


def test_an_equal_table_is_all_right() -> None:
    assert compare(PAGE, [PAGE]) == Score(cells=3, right=3, values_only=0, extra=0)


def test_spaces_do_not_matter() -> None:
    assert (
        compare(PAGE, [(("", "2024", "2023"), ("Cash", "$5", "7"), ("Debt", "—", ""))]).right == 3
    )


def test_a_wrong_header_counts_as_wrong() -> None:
    found = (("", "2024", "2022"), *PAGE[1:])
    assert compare(PAGE, [found]) == Score(cells=3, right=2, values_only=1, extra=0)


def test_a_wrong_label_and_an_invented_value_count_as_wrong() -> None:
    found = (PAGE[0], ("Cash and debt", "$ 5", "7"), ("Debt", "—", "9"))
    assert compare(PAGE, [found]) == Score(cells=3, right=1, values_only=2, extra=1)


def test_a_table_that_was_not_found_scores_nothing() -> None:
    assert compare(PAGE, []) == Score(cells=3, right=0, values_only=0, extra=0)
