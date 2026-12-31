"""Named formulas against results worked out by hand, and their periods (AC-6)."""

from decimal import Decimal

import pytest
from app.calculation.engine import Calculation
from app.calculation.formulas import FORMULAS, calculate_formula
from app.calculation.program import CalculationError, ErrorCode, Operand
from app.ingestion.finqa import RawPage
from app.normalization.pages import build_page

DOC = "EXMP/2023/page_10.pdf"
TABLE = (
    ("in millions", "2023", "2022", "2020", "2022 2021"),
    ("revenue", "$ 800", "$ 500", "$ 400", "1"),
    ("gross profit", "200", "150", "100", "1"),
    ("operating income", "80", "60", "50", "1"),
    ("net income", "40", "-20 ( 20 )", "30", "1"),
    ("current assets", "300", "250", "200", "1"),
    ("current liabilities", "200", "100", "100", "1"),
    ("total debt", "600", "500", "400", "1"),
    ("equity", "400", "300", "200", "1"),
    ("total assets", "1000", "900", "800", "1"),
)
EVIDENCE = build_page(
    RawPage(DOC, (), ("a deal over 3 years was worth $ 100 million .",), TABLE, TABLE)
).evidence
ROWS = {row[0]: index for index, row in enumerate(TABLE)}
COLUMNS = {"2023": 1, "2022": 2, "2020": 3, "unclear": 4}


def cell(row: str, period: str) -> Operand:
    raw = TABLE[ROWS[row]][COLUMNS[period]].split(" (")[0]
    source_id = f"{DOC}#table_{ROWS[row]}_c{COLUMNS[period]}"
    return Operand(kind="source", source_id=source_id, raw=raw)


def constant(raw: str) -> Operand:
    return Operand(kind="constant", raw=raw)


def run(name: str, **inputs: Operand) -> Calculation:
    return calculate_formula(name, inputs, EVIDENCE)


@pytest.mark.parametrize(
    ("name", "rows", "value", "display"),
    [
        # Each value worked out by hand from the 2023 column.
        ("gross_margin", {"gross_profit": "gross profit", "revenue": "revenue"}, "0.25", "25%"),
        (
            "operating_margin",
            {"operating_income": "operating income", "revenue": "revenue"},
            "0.1",
            "10%",
        ),
        ("net_margin", {"net_income": "net income", "revenue": "revenue"}, "0.05", "5%"),
        (
            "current_ratio",
            {"current_assets": "current assets", "current_liabilities": "current liabilities"},
            "1.5",
            "1.5x",
        ),
        ("debt_to_equity", {"total_debt": "total debt", "total_equity": "equity"}, "1.5", "1.5x"),
        (
            "return_on_assets",
            {"net_income": "net income", "total_assets": "total assets"},
            "0.04",
            "4%",
        ),
        ("return_on_equity", {"net_income": "net income", "total_equity": "equity"}, "0.1", "10%"),
    ],
)
def test_formula_for_one_period(name: str, rows: dict[str, str], value: str, display: str) -> None:
    result = run(name, **{part: cell(row, "2023") for part, row in rows.items()})

    assert (result.value, result.display) == (Decimal(value), display)
    assert result.limitations == ()
    assert len(result.citations) == 2


def test_growth() -> None:
    result = run("growth", start=cell("revenue", "2022"), end=cell("revenue", "2023"))

    assert (result.value, result.display) == (Decimal("0.6"), "60%")  # 300 / 500
    assert result.formula == "(800 - 500) / 500"


def test_cagr() -> None:
    result = run(
        "cagr",
        start=cell("revenue", "2020"),
        end=cell("revenue", "2023"),
        years=constant("3"),
    )

    # 800 / 400 = 2, and the third root of 2 is 1.259921...
    assert isinstance(result.value, Decimal)
    assert abs(result.value - Decimal("0.2599210498948732")) < Decimal("1e-15")
    assert result.display == "25.99%"


def test_every_formula_has_a_test() -> None:
    assert set(FORMULAS) == {
        *("growth", "cagr", "gross_margin", "operating_margin", "net_margin"),
        *("current_ratio", "debt_to_equity", "return_on_assets", "return_on_equity"),
    }


@pytest.mark.parametrize(
    ("name", "inputs"),
    [
        ("net_margin", {"net_income": ("net income", "2023"), "revenue": ("revenue", "2022")}),
        ("growth", {"start": ("revenue", "2023"), "end": ("revenue", "2023")}),
        ("growth", {"start": ("revenue", "2023"), "end": ("revenue", "2022")}),
        ("cagr", {"start": ("revenue", "2022"), "end": ("revenue", "2023")}),  # not 3 years
    ],
)
def test_wrong_periods_are_refused(name: str, inputs: dict[str, tuple[str, str]]) -> None:
    operands = {part: cell(*place) for part, place in inputs.items()}
    if name == "cagr":
        operands["years"] = constant("3")

    with pytest.raises(CalculationError) as caught:
        run(name, **operands)

    assert caught.value.code is ErrorCode.PERIOD_MISMATCH


@pytest.mark.parametrize(
    "end",
    [
        cell("revenue", "unclear"),  # two years in one label
        Operand(kind="source", source_id=f"{DOC}#text_0", raw="100 million"),
    ],
)
def test_an_unclear_period_is_reported(end: Operand) -> None:
    result = run("growth", start=cell("revenue", "2022"), end=end)

    assert any("period" in limitation for limitation in result.limitations)


def test_growth_from_a_negative_value_comes_with_a_warning() -> None:
    result = run("growth", start=cell("net income", "2022"), end=cell("net income", "2023"))

    assert result.value == -3  # (40 - -20) / -20, although the company improved
    assert any("negative" in limitation for limitation in result.limitations)


def test_cagr_of_a_sign_change_has_no_result() -> None:
    with pytest.raises(CalculationError) as caught:
        run(
            "cagr",
            start=cell("net income", "2022"),
            end=cell("net income", "2023"),
            years=constant("1"),
        )
    # With one year the root exists, but a growth rate from a loss to a profit does not.
    assert caught.value.code is ErrorCode.NOT_A_NUMBER


@pytest.mark.parametrize(
    ("name", "inputs"),
    [
        ("profit", {}),
        ("growth", {"start": cell("revenue", "2022")}),
        (
            "growth",
            {
                "start": cell("revenue", "2022"),
                "end": cell("revenue", "2023"),
                "extra": constant("1"),
            },
        ),
        (
            "growth",
            {"start": cell("revenue", "2022"), "end": Operand(kind="step", raw="#0")},
        ),
    ],
)
def test_wrong_name_or_inputs(name: str, inputs: dict[str, Operand]) -> None:
    with pytest.raises(CalculationError) as caught:
        calculate_formula(name, inputs, EVIDENCE)

    assert caught.value.code in (ErrorCode.UNKNOWN_OPERATION, ErrorCode.INVALID_ARGUMENTS)
