"""The product engine: exact results, units, citations, and a typed error for each mistake."""

from decimal import Decimal

import pytest
from app.calculation.engine import Calculation, calculate, look_up
from app.calculation.program import CalculationError, ErrorCode, Operand, Program, ResultKind, Step
from app.ingestion.finqa import RawPage
from app.normalization.pages import build_page

DOC = "EXMP/2023/page_10.pdf"
TABLE = (
    ("in millions", "2023", "2022"),
    ("revenue", "$ 650", "$ 500"),
    ("net loss", "$ -5 ( 5 )", "$ -7 ( 7 )"),
    ("tax rate", "21% ( 21 % )", "20% ( 20 % )"),
    ("gaps", "-", "3"),
    ("nothing", "0", "0"),
    ("mixed", "$ 1", "€ 2"),
    ("revenue", "9", "9"),
)
TEXT = (
    "we paid $ 300 thousand in fees and 2.5% in interest .",
    "the rent was 40 and later 40 again , with 12 leases .",
    "a deal of € 7 million closed .",
    "5 units and 5 million barrels .",
)
EVIDENCE = build_page(RawPage(DOC, (), TEXT, TABLE, TABLE)).evidence


def cell(row: int, column: int, raw: str) -> Operand:
    return Operand(kind="source", source_id=f"{DOC}#table_{row}_c{column}", raw=raw)


def text(index: int, raw: str) -> Operand:
    return Operand(kind="source", source_id=f"{DOC}#text_{index}", raw=raw)


def row(index: int) -> Operand:
    return Operand(kind="source", source_id=f"{DOC}#table_{index}", raw="")


def constant(raw: str) -> Operand:
    return Operand(kind="constant", raw=raw)


def step(index: int) -> Operand:
    return Operand(kind="step", raw=f"#{index}")


REVENUE, EARLIER = cell(1, 1, "650"), cell(1, 2, "500")


def run(*steps: tuple[str, list[Operand]], kind: ResultKind = "number") -> Calculation:
    program = Program(steps=[Step(op=op, args=args) for op, args in steps], result_kind=kind)
    return calculate(program, EVIDENCE)


def test_growth_with_its_whole_trace() -> None:
    result = run(("subtract", [REVENUE, EARLIER]), ("divide", [step(0), EARLIER]), kind="ratio")

    assert result.value == Decimal("0.3")
    assert result.display == "30%"
    assert result.formula == "(650 - 500) / 500"
    assert [s.value for s in result.steps] == [Decimal(150), Decimal("0.3")]
    assert [c.source_id for c in result.citations] == [f"{DOC}#table_1_c1", f"{DOC}#table_1_c2"]
    assert result.citations[0].label == "revenue, 2023"
    assert result.citations[0].raw == "$ 650"
    assert result.currency is None
    assert result.limitations == ()


@pytest.mark.parametrize(
    ("op", "args", "kind", "value", "display"),
    [
        ("add", [REVENUE, EARLIER], "number", "1150", "$ 1,150 million"),
        ("subtract", [EARLIER, REVENUE], "number", "-150", "-$ 150 million"),
        ("add", [cell(2, 1, "-5"), REVENUE], "number", "645", "$ 645 million"),
        ("divide", [REVENUE, constant("2")], "number", "325", "$ 325 million"),
        ("multiply", [REVENUE, cell(3, 1, "21%")], "number", "136.5", "$ 136.5 million"),
        ("divide", [REVENUE, EARLIER], "ratio", "1.3", "130%"),
        ("subtract", [cell(3, 1, "21%"), cell(3, 2, "20%")], "ratio", "0.01", "1%"),
        ("add", [REVENUE, text(0, "300 thousand")], "number", "650.3", "$ 650.3 million"),
        ("exp", [constant("4"), constant("2")], "number", "16", "16"),
        ("greater", [REVENUE, EARLIER], "boolean", True, "yes"),
        ("greater", [EARLIER, REVENUE], "boolean", False, "no"),
        ("table_sum", [row(1)], "number", "1150", "$ 1,150 million"),
        ("table_average", [row(1)], "number", "575", "$ 575 million"),
        ("table_max", [row(2)], "number", "-5", "-$ 5 million"),
        ("table_min", [row(2)], "number", "-7", "-$ 7 million"),
    ],
)
def test_operation(
    op: str, args: list[Operand], kind: ResultKind, value: str | bool, display: str
) -> None:
    result = run((op, args), kind=kind)

    assert result.value == (value if isinstance(value, bool) else Decimal(value))
    assert result.display == display


def test_a_table_operation_cites_every_cell_it_used() -> None:
    result = run(("table_sum", [row(1)]))

    assert [c.raw for c in result.citations] == ["$ 650", "$ 500"]
    assert result.formula == "sum(650, 500)"


def test_a_repeated_row_label_is_no_problem() -> None:
    assert run(("table_sum", [row(7)])).value == 18


def test_an_unknown_scale_is_reported_and_not_guessed() -> None:
    result = run(("divide", [text(1, "12"), constant("2")]))

    assert result.value == 6
    assert result.unit_multiplier is None
    assert "does not state the scale" in result.limitations[0]


def test_nothing_is_rounded_before_display() -> None:
    result = run(("divide", [EARLIER, cell(1, 1, "650")]), kind="ratio")

    assert str(result.value).startswith("0.76923076923076923076")
    assert result.display == "76.92%"


THOUSAND = constant("1000")
ERRORS: list[tuple[ErrorCode, int, list[tuple[str, list[Operand]]], ResultKind]] = [
    (ErrorCode.UNKNOWN_OPERATION, 1, [("power", [REVENUE, EARLIER])], "number"),
    (ErrorCode.UNKNOWN_OPERATION, 1, [("__import__", [REVENUE, EARLIER])], "number"),
    (ErrorCode.INVALID_ARGUMENTS, 1, [("add", [REVENUE])], "number"),
    (ErrorCode.INVALID_ARGUMENTS, 1, [("add", [REVENUE, row(1)])], "number"),
    (ErrorCode.INVALID_ARGUMENTS, 1, [("table_sum", [REVENUE])], "number"),
    (ErrorCode.INVALID_ARGUMENTS, 1, [("table_sum", [constant("1")])], "number"),
    (ErrorCode.INVALID_ARGUMENTS, 1, [("table_sum", [text(0, "300")])], "number"),
    (ErrorCode.INVALID_ARGUMENTS, 1, [], "number"),
    (ErrorCode.INVALID_ARGUMENTS, 21, [("add", [REVENUE, REVENUE])] * 21, "number"),
    (ErrorCode.BAD_REFERENCE, 1, [("add", [step(0), REVENUE])], "number"),
    (ErrorCode.BAD_REFERENCE, 1, [("add", [step(1), REVENUE])] * 2, "number"),
    (
        ErrorCode.BAD_REFERENCE,
        1,
        [("add", [Operand(kind="step", raw="first"), REVENUE])],
        "number",
    ),
    (
        ErrorCode.BAD_REFERENCE,
        2,
        [("greater", [REVENUE, EARLIER]), ("add", [step(0), REVENUE])],
        "number",
    ),
    (ErrorCode.MISSING_OPERAND, 1, [("add", [cell(99, 1, "5"), REVENUE])], "number"),
    (ErrorCode.MISSING_OPERAND, 1, [("add", [cell(4, 1, "-"), REVENUE])], "number"),
    (ErrorCode.MISSING_OPERAND, 1, [("table_sum", [row(4)])], "number"),
    (
        ErrorCode.MISSING_OPERAND,
        1,
        [("add", [Operand(kind="source", raw="650"), REVENUE])],
        "number",
    ),
    (ErrorCode.OPERAND_MISMATCH, 1, [("add", [cell(1, 1, "651"), REVENUE])], "number"),
    (ErrorCode.OPERAND_MISMATCH, 1, [("add", [cell(2, 1, "5"), REVENUE])], "number"),
    (ErrorCode.OPERAND_MISMATCH, 1, [("add", [cell(3, 1, "21"), REVENUE])], "number"),
    (ErrorCode.OPERAND_MISMATCH, 1, [("add", [cell(1, 1, "many"), REVENUE])], "number"),
    (ErrorCode.OPERAND_MISMATCH, 1, [("add", [text(3, "5"), REVENUE])], "number"),
    (ErrorCode.CONSTANT_NOT_APPROVED, 1, [("add", [constant("13"), REVENUE])], "number"),
    (ErrorCode.CONSTANT_NOT_APPROVED, 1, [("add", [constant("ten"), REVENUE])], "number"),
    (ErrorCode.CONSTANT_NOT_APPROVED, 1, [("add", [constant("NaN"), REVENUE])], "number"),
    (ErrorCode.UNIT_MISMATCH, 1, [("add", [REVENUE, cell(3, 1, "21%")])], "number"),
    (ErrorCode.UNIT_MISMATCH, 1, [("add", [REVENUE, constant("3")])], "number"),
    (ErrorCode.UNIT_MISMATCH, 1, [("greater", [REVENUE, text(1, "12")])], "boolean"),
    (ErrorCode.UNIT_MISMATCH, 1, [("multiply", [REVENUE, EARLIER])], "number"),
    (ErrorCode.UNIT_MISMATCH, 1, [("exp", [REVENUE, constant("2")])], "number"),
    (ErrorCode.CURRENCY_MISMATCH, 1, [("subtract", [REVENUE, text(2, "7 million")])], "number"),
    (ErrorCode.CURRENCY_MISMATCH, 1, [("divide", [REVENUE, text(2, "7 million")])], "ratio"),
    (ErrorCode.CURRENCY_MISMATCH, 1, [("table_sum", [row(6)])], "number"),
    (ErrorCode.SCALE_ERROR, 1, [("divide", [REVENUE, THOUSAND])], "number"),
    (ErrorCode.SCALE_ERROR, 1, [("multiply", [THOUSAND, REVENUE])], "number"),
    (ErrorCode.SCALE_ERROR, 1, [("divide", [cell(3, 1, "21%"), constant("100")])], "ratio"),
    (
        ErrorCode.SCALE_ERROR,
        2,
        [("divide", [REVENUE, EARLIER]), ("multiply", [step(0), constant("100")])],
        "ratio",
    ),
    (ErrorCode.DIVISION_BY_ZERO, 1, [("divide", [REVENUE, cell(5, 1, "0")])], "ratio"),
    (ErrorCode.NOT_A_NUMBER, 1, [("exp", [constant("2"), constant("365")])], "number"),
    (
        ErrorCode.NOT_A_NUMBER,
        2,
        [("divide", [constant("1"), constant("2")]), ("exp", [constant("-1"), step(0)])],
        "number",
    ),
    (
        ErrorCode.NOT_A_NUMBER,
        2,
        [("subtract", [constant("1"), constant("1")]), ("exp", [step(0), constant("-1")])],
        "number",
    ),
    (ErrorCode.WRONG_RESULT_KIND, 1, [("add", [REVENUE, EARLIER])], "boolean"),
    (ErrorCode.WRONG_RESULT_KIND, 1, [("greater", [REVENUE, EARLIER])], "number"),
    (ErrorCode.WRONG_RESULT_KIND, 1, [("add", [REVENUE, EARLIER])], "ratio"),
]


@pytest.mark.parametrize(("code", "at_step", "steps", "kind"), ERRORS)
def test_typed_error(
    code: ErrorCode, at_step: int, steps: list[tuple[str, list[Operand]]], kind: ResultKind
) -> None:
    with pytest.raises(CalculationError) as caught:
        run(*steps, kind=kind)

    assert (caught.value.code, caught.value.step) == (code, at_step)


def test_every_error_code_has_a_test() -> None:
    only_for_formulas = {ErrorCode.PERIOD_MISMATCH}  # see test_formulas.py

    assert {code for code, *_ in ERRORS} == set(ErrorCode) - only_for_formulas


def test_a_sign_mismatch_shows_the_value_from_the_source() -> None:
    with pytest.raises(CalculationError, match="-5"):
        run(("add", [cell(2, 1, "5"), REVENUE]))


def test_the_whole_program_is_checked_before_the_first_step_runs() -> None:
    # Step 1 would divide by zero. The unknown operation in step 2 is reported instead.
    with pytest.raises(CalculationError) as caught:
        run(("divide", [REVENUE, cell(5, 1, "0")]), ("power", [step(0), step(0)]))

    assert caught.value.code is ErrorCode.UNKNOWN_OPERATION


def test_the_same_number_twice_in_a_sentence_is_fine_when_its_unit_is_the_same() -> None:
    assert run(("subtract", [text(1, "40"), text(1, "12")])).value == 28


LEASES = (
    ("", "total ( in millions )", "other"),
    ("buildings", "1953", "7"),
    ("total", "$ 2089 million", "$ 9 million"),
)
LEASE_PAGE = build_page(
    RawPage(
        DOC, (), ("it paid about 40 cents in 3.5 years .", "a fee of $ 5 million ."), LEASES, LEASES
    )
)


def divided(a: Operand, b: Operand) -> Calculation:
    step = Step(op="divide", args=[a, b])
    return calculate(Program(steps=[step], result_kind="ratio"), LEASE_PAGE.evidence)


def test_a_share_within_one_column_takes_the_scale_of_the_other_cell() -> None:
    result = divided(cell(1, 1, "1953"), cell(2, 1, "$ 2089 million"))

    assert (result.display, result.currency) == ("93.49%", None)
    assert "Both sides of a division were assumed to have the same scale." in result.limitations


@pytest.mark.parametrize(
    "other",
    [cell(2, 2, "$ 9 million"), text(1, "$ 5 million")],
    ids=["another column", "a sentence"],
)
def test_the_scale_is_never_taken_from_anywhere_else(other: Operand) -> None:
    with pytest.raises(CalculationError) as caught:
        divided(cell(1, 1, "1953"), other)
    assert caught.value.code is ErrorCode.WRONG_RESULT_KIND


def test_a_sum_in_one_column_stays_strict() -> None:
    step = Step(op="add", args=[cell(1, 1, "1953"), cell(2, 1, "$ 2089 million")])
    with pytest.raises(CalculationError) as caught:
        calculate(Program(steps=[step], result_kind="number"), LEASE_PAGE.evidence)
    assert caught.value.code is ErrorCode.UNIT_MISMATCH


@pytest.mark.parametrize("raw", ["3.5 years", "approximately 3.5", "about 3.5 years"])
def test_harmless_words_around_a_number_are_ignored(raw: str) -> None:
    found = look_up(text(0, raw), LEASE_PAGE.evidence)
    assert (found.value, found.citations[0].raw) == (Decimal("3.5"), "3.5")


@pytest.mark.parametrize("raw", ["40 cents", "40 mmboe", "3.5 or 40", "years"])
def test_words_that_change_a_number_are_refused(raw: str) -> None:
    with pytest.raises(CalculationError) as caught:
        look_up(text(0, raw), LEASE_PAGE.evidence)
    assert caught.value.code is ErrorCode.OPERAND_MISMATCH
