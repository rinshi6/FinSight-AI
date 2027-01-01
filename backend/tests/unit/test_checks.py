"""The checks after the calculation: hard ones on the numbers, and hints about the question."""

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest
from app.calculation.engine import Calculation, calculate
from app.calculation.program import Operand, Program, Step
from app.ingestion.finqa import RawPage
from app.normalization.numbers import Number, read_cell
from app.normalization.pages import EvidenceUnit, build_page
from app.verification.checks import check_claim, check_recalculation, check_sources, verify

DOC = "EXMP/2023/page_10.pdf"
TABLE = (
    ("in millions", "2023", "2022", "2021"),
    ("revenue", "$ 650", "$ 500", "$ 400"),
    ("costs", "-300 ( 300 )", "-250 ( 250 )", "-200 ( 200 )"),
    ("margin", "12% ( 12 % )", "10% ( 10 % )", "9% ( 9 % )"),
)
EVIDENCE = build_page(
    RawPage(DOC, ("rent was $ 2.5 billion in 2023 .",), (), TABLE, TABLE)
).evidence
RAW = {"table_1_c1": "650", "table_1_c2": "500", "table_1_c3": "400", "table_2_c1": "-300"}
RAW |= {"table_2_c2": "-250", "table_3_c1": "12%", "table_3_c2": "10%", "text_0": "2.5"}


def program(*steps: tuple[str, ...], kind: Any = "number") -> Program:
    def operand(text: str) -> Operand:
        if text.startswith("#"):
            return Operand(kind="step", raw=text)
        if text.lstrip("-").isdigit():
            return Operand(kind="constant", raw=text)
        return Operand(kind="source", source_id=f"{DOC}#{text}", raw=RAW.get(text, ""))

    typed = [Step(op=op, args=[operand(each) for each in args]) for op, *args in steps]
    return Program(steps=typed, result_kind=kind)


GROWTH = program(
    ("subtract", "table_1_c1", "table_1_c2"), ("divide", "#0", "table_1_c2"), kind="ratio"
)


def failed(question: str, checked: Program, evidence: Any = EVIDENCE) -> list[str]:
    result = calculate(checked, evidence)
    return [c.name for c in verify(question, checked, result, evidence) if not c.passed]


def changed(unit_id: str, **changes: Any) -> tuple[EvidenceUnit, ...]:
    return tuple(replace(u, **changes) if u.id.endswith(unit_id) else u for u in EVIDENCE)


def test_a_good_answer_passes_every_check() -> None:
    result = calculate(GROWTH, EVIDENCE)
    checks = verify("how much did revenue grow from 2022 to 2023?", GROWTH, result, EVIDENCE)

    assert [check.name for check in checks] == [
        "sources", "recalculation", "years", "direction", "share", "result_kind",
    ]  # fmt: skip
    assert all(check.passed and not check.detail for check in checks)


def cited(**changes: Any) -> Calculation:
    """The growth, with something changed in its first citation."""
    result = calculate(GROWTH, EVIDENCE)
    first, *others = result.citations
    return replace(result, citations=(replace(first, **changes), *others))


@pytest.mark.parametrize(
    "changes",
    [
        {"value": Decimal(560)},
        {"raw": "$ 651"},
        {"currency": "EUR"},
        {"unit_multiplier": Decimal(1000)},
        {"source_id": f"{DOC}#table_9_c1"},
        {"source_id": f"{DOC}#table_1_c2"},
    ],
)
def test_a_citation_that_differs_from_its_source_is_noticed(changes: dict[str, Any]) -> None:
    check = check_sources(cited(**changes), EVIDENCE)

    assert not check.passed
    assert "table_" in check.detail


def test_a_source_that_changed_is_noticed() -> None:
    result = calculate(GROWTH, EVIDENCE)
    assert check_sources(result, EVIDENCE).passed
    row = next(unit for unit in EVIDENCE if unit.id.endswith("#table_1"))
    cells = tuple(replace(c, raw=c.raw.replace("650", "950")) for c in row.cells)
    assert not check_sources(result, changed("#table_1", cells=cells)).passed


def test_a_number_from_a_sentence_is_read_again() -> None:
    share = program(("divide", "table_1_c1", "text_0"), kind="ratio")
    result = calculate(share, EVIDENCE)

    assert check_sources(result, EVIDENCE).passed
    assert not check_sources(result, changed("#text_0", text="rent was $ 2.4 billion .")).passed


@pytest.mark.parametrize(
    "steps",
    [
        [("subtract", "table_1_c1", "table_1_c2"), ("divide", "#0", "table_1_c2")],
        [("divide", "table_1_c1", "text_0")],  # millions by billions
        [("add", "table_1_c1", "text_0"), ("multiply", "#0", "table_3_c1")],
        [("table_average", "table_1")],
        [("table_sum", "table_2"), ("divide", "#0", "3")],
        [("table_max", "table_2")],
        [("table_min", "table_3")],
        [("divide", "table_1_c1", "table_1_c3"), ("divide", "1", "2"), ("exp", "#0", "#1")],
        [("divide", "table_1_c1", "table_1_c3"), ("exp", "#0", "-1")],
        [("greater", "table_1_c1", "text_0")],
    ],
)
def test_the_second_calculation_agrees(steps: list[tuple[str, ...]]) -> None:
    checked = program(*steps, kind="boolean" if steps[-1][0] == "greater" else "number")
    result = calculate(checked, EVIDENCE)
    wrong = (not result.value) if isinstance(result.value, bool) else result.value * 2

    assert check_recalculation(checked, result).passed
    assert not check_recalculation(checked, replace(result, value=wrong)).passed


def test_a_missing_scale_cancels_out_only_within_one_column() -> None:
    table = (("", "sites", "cost"), ("a", "$ 9 million", "20"), ("b", "3", "40"))
    page = build_page(RawPage(DOC, (), (), table, table)).evidence

    def divided(first: str, second: str) -> Calculation:
        steps = [Step(op="divide", args=[cell(first), cell(second)])]
        checked = Program(steps=steps, result_kind="number")
        result = calculate(checked, page)
        assert check_recalculation(checked, result).passed
        return result

    raw = {"table_1_c1": "9", "table_2_c1": "3", "table_1_c2": "20"}

    def cell(short: str) -> Operand:
        return Operand(kind="source", source_id=f"{DOC}#{short}", raw=raw[short])

    assert divided("table_1_c1", "table_2_c1").unit_multiplier == 1
    assert divided("table_1_c1", "table_1_c2").unit_multiplier == 10**6


@pytest.mark.parametrize(
    ("text", "first", "second"),
    [
        ("sales were 5000 in 2022 and 7000 in 2023 .", "7,000", "5,000"),
        ("the rate was .5 in 2022 and .7 in 2023 .", "0.7", "0.5"),
        ("it paid 5 million and 5% ( 5 % ) of sales .", "5 million", "5%"),
        ("it paid 5% ( 5 % ) of sales and 5 million .", "about 5 million", "5 percent"),
    ],
)
def test_a_number_may_be_written_differently_than_in_its_sentence(
    text: str, first: str, second: str
) -> None:
    page = build_page(RawPage(DOC, (text,), (), TABLE, TABLE)).evidence
    args = [Operand(kind="source", source_id=f"{DOC}#text_0", raw=raw) for raw in (first, second)]
    checked = Program(steps=[Step(op="divide", args=args)], result_kind="number")

    assert check_recalculation(checked, calculate(checked, page)).passed


def test_a_row_does_not_include_its_label() -> None:
    table = (("votes", "for", "against"), ("200", "30", "20"))
    page = build_page(RawPage(DOC, (), (), table, table)).evidence
    row = Operand(kind="source", source_id=f"{DOC}#table_1", raw="")
    label = Operand(kind="source", source_id=f"{DOC}#table_1_c0", raw="200")
    steps = [Step(op="table_sum", args=[row])]
    steps.append(Step(op="divide", args=[label, Operand(kind="step", raw="#0")]))
    checked = Program(steps=steps, result_kind="number")

    assert check_recalculation(checked, calculate(checked, page)).passed


def test_a_looked_up_number_is_its_own_calculation() -> None:
    nothing = Program(steps=[], result_kind="number")
    one = calculate(program(("add", "table_1_c1", "table_1_c2")), EVIDENCE)
    found = replace(one, value=Decimal(650), steps=(), citations=one.citations[:1])

    assert check_recalculation(nothing, found).passed
    assert not check_recalculation(nothing, replace(found, value=Decimal(560))).passed


@pytest.mark.parametrize(
    ("question", "checked", "expected"),
    [
        # A year that is not the question's.
        ("what was the growth of revenue from 2016 to 2017?", GROWTH, ["years"]),
        ("what was the growth of revenue from 2025 to 2026?", GROWTH, ["years"]),
        # 2019 is not on the page at all.
        ("how much did revenue grow from 2019 to 2023?", GROWTH, ["years"]),
        ("how much did revenue grow in 2023 , as planned in 2019?", GROWTH, []),
        # 2021 is in the row, but was not used.
        ("what was the growth of revenue from 2021 to 2023?", GROWTH, ["years"]),
        ("what was the growth of revenue in 2023?", GROWTH, []),
        ("what was the growth of revenue after 2016?", GROWTH, []),
        ("how did revenue change?", GROWTH, []),
        (
            "what was the change in revenue from 2022 to 2023?",
            program(("subtract", "table_1_c2", "table_1_c1")),
            ["direction"],
        ),
        (
            "what was the decline in revenue from 2022 to 2023?",
            program(("subtract", "table_1_c2", "table_1_c1")),
            [],
        ),
        (
            "by how much did revenue grow from 2022 to 2023?",
            program(
                ("subtract", "table_1_c1", "table_1_c2"),
                ("divide", "#0", "table_1_c1"),
                kind="ratio",
            ),
            ["direction"],
        ),
        (
            "what percentage of revenue were the costs in 2023?",
            program(("divide", "table_1_c1", "table_2_c1"), kind="ratio"),
            ["share"],
        ),
        (
            "what percentage of the 2022 revenue was the 2023 revenue?",
            program(("divide", "table_1_c1", "table_1_c2"), kind="ratio"),
            ["share"],
        ),
        (
            "what percentage of the 2022 revenue was the 2021 revenue?",
            program(("divide", "table_1_c3", "table_1_c2"), kind="ratio"),
            [],
        ),
        (
            "what was the percentage growth of revenue from 2022 to 2023?",
            program(("subtract", "table_1_c1", "table_1_c2")),
            ["result_kind"],
        ),
        (
            "by how many percentage points did the margin change from 2022 to 2023?",
            program(("subtract", "table_3_c1", "table_3_c2")),
            [],
        ),
    ],
)
def test_the_calculation_is_compared_with_the_question(
    question: str, checked: Program, expected: list[str]
) -> None:
    assert failed(question, checked) == expected


def test_a_warning_names_what_it_means() -> None:
    result = calculate(GROWTH, EVIDENCE)
    checks = verify("growth of revenue from 2021 to 2023?", GROWTH, result, EVIDENCE)
    detail = next(check.detail for check in checks if check.name == "years")

    assert "2021" in detail


@pytest.mark.parametrize(
    ("claimed", "passed"),
    [
        ("$ 650 million", True),
        ("650", True),  # as the page prints it
        ("$ 0.65 billion", True),
        ("0.7 billion", True),  # correctly rounded
        ("0.6 billion", True),  # exactly between two, so both are right
        ("0.5 billion", False),
        ("$ 651 million", False),
        ("650 thousand", False),
        ("€ 650 million", False),
        ("650%", False),
        ("$ 1 billion", False),  # rounded to its digits, but far off
        ("0 billion", False),
    ],
)
def test_a_number_from_a_report_is_compared(claimed: str, passed: bool) -> None:
    number = read_cell(claimed)
    assert isinstance(number, Number)
    total = calculate(program(("table_max", "table_1")), EVIDENCE)
    check = check_claim(number, total)

    assert check.passed is passed
    assert passed or "650 million" in check.detail


def test_a_claimed_percentage_is_compared_with_a_ratio() -> None:
    growth = calculate(GROWTH, EVIDENCE)
    claims = {
        text: check_claim(read_cell(text), growth).passed  # type: ignore[arg-type]
        for text in ("30%", "29.6%", "0.3", "0", "$ 0.3")
    }

    assert claims == {"30%": True, "29.6%": False, "0.3": True, "0": False, "$ 0.3": False}


def test_a_page_often_prints_the_currency_only_once() -> None:
    table = (("", "2023"), ("revenue", "$ 650"), ("net earnings", "90"))
    page = build_page(RawPage(DOC, (), (), table, table)).evidence
    args = [Operand(kind="source", source_id=f"{DOC}#table_2", raw="")]
    earnings = calculate(
        Program(steps=[Step(op="table_max", args=args)], result_kind="number"), page
    )

    assert earnings.currency is None
    assert check_claim(read_cell("$ 90"), earnings).passed  # type: ignore[arg-type]


def test_a_number_cannot_match_a_yes() -> None:
    answer = calculate(program(("greater", "table_1_c1", "table_1_c2"), kind="boolean"), EVIDENCE)
    assert not check_claim(read_cell("1"), answer).passed  # type: ignore[arg-type]
