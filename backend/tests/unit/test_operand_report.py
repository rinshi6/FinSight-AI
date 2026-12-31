"""Each number in a gold program is found on its page, or gets one reason (AC-4)."""

import pytest
from app.evaluation.labels import Label
from app.evaluation.operand_report import Match, compare, gold_operands, to_markdown
from app.ingestion.finqa import RawPage
from app.normalization.pages import Page, build_page

KEY = "dev:ACME/2020/page_1.pdf-1"


def label(program: str) -> Label:
    return Label(key=KEY, program=program, exe_ans=0.0, gold_inds={}, answer="")


@pytest.fixture
def page() -> Page:
    table = (("", "2020"), ("sales", "$ 5829"), ("tax", "-134 ( 134 )"), ("a7x", "is0-ne"))
    text = ("growth was 23.6% ( 23.6 % ) in 2020 .", "a loss of -1.5% ( -1.5 % ) .")
    return build_page(RawPage("ACME/2020/page_1.pdf", text, (), table, table))


def test_operands_are_the_numbers_a_program_takes_from_the_page() -> None:
    program = "subtract(5829, -134), divide(#0, const_100), table_max(net sales, 2020, none)"

    assert gold_operands(program) == ["5829", "-134"]


@pytest.mark.parametrize(
    ("operand", "match"),
    [
        ("5829", Match.EXACT),
        ("-134", Match.EXACT),
        ("23.6%", Match.EXACT),
        ("-1.5%", Match.EXACT),
        ("134", Match.SIGN),
        ("1.5%", Match.SIGN),
        ("23.6", Match.PERCENT),
        ("1.5", Match.PERCENT),  # the sign differs too, but one reason is enough
        ("1000", Match.NOT_ON_PAGE),
        ("7", Match.MISSED),  # the digit is on the page, so not reading it is our fault
    ],
)
def test_each_difference_gets_one_reason(page: Page, operand: str, match: Match) -> None:
    [result] = compare(label(f"add({operand}, const_1)"), page)

    assert (result.key, result.operand, result.match) == (KEY, operand, match)


def test_report_counts_everything_and_lists_the_exceptions(page: Page) -> None:
    results = compare(label("add(5829, 134), add(#0, 1000)"), page)

    text = to_markdown({"dev": results})

    assert "| dev | 3 | 1 (33.33%) | 1 | 0 | 1 | 0 |" in text
    assert "| ACME/2020/page_1.pdf-1 | dev | 134 |" in text
    assert "| ACME/2020/page_1.pdf-1 | dev | 1000 |" in text
    assert "| 5829 |" not in text  # exact matches are only counted
