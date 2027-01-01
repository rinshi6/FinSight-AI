"""The damaged programs: each kind changes one thing, and the report counts who notices."""

import pytest
from app.calculation.program import Operand, Program, Step
from app.evaluation.seeded_errors import Kind, Seeded, damage, seed, to_markdown
from app.ingestion.finqa import RawPage
from app.normalization.pages import build_page

DOC = "EXMP/2023/page_10.pdf"
TABLE = (
    ("", "2023", "2022"),
    ("revenue", "$ 650", "$ 500"),
    ("costs", "$ 300", "$ 250"),
    ("margin", "12% ( 12 % )", "10% ( 10 % )"),
)
EVIDENCE = build_page(RawPage(DOC, (), (), TABLE, TABLE)).evidence
QUESTION = "what was the percentage growth of revenue from 2022 to 2023?"


def cell(short: str, raw: str) -> Operand:
    return Operand(kind="source", source_id=f"{DOC}#{short}", raw=raw)


NOW, BEFORE = cell("table_1_c1", "$ 650"), cell("table_1_c2", "$ 500")
GROWTH = Program(
    steps=[
        Step(op="subtract", args=[NOW, BEFORE]),
        Step(op="divide", args=[Operand(kind="step", raw="#0"), BEFORE]),
    ],
    result_kind="ratio",
)


def sources(program: Program) -> list[tuple[str | None, str]]:
    return [(a.source_id, a.raw) for s in program.steps for a in s.args if a.kind == "source"]


@pytest.mark.parametrize(
    ("kind", "allowed"),
    [
        (Kind.YEAR, {("table_1_c1", "$ 650"), ("table_1_c2", "$ 500")}),
        (Kind.UNIT, {("table_3_c1", "12% ( 12 % )"), ("table_3_c2", "10% ( 10 % )")}),
        (Kind.ROW, {("table_2_c1", "$ 300"), ("table_2_c2", "$ 250")}),
    ],
)
def test_another_cell_is_used_everywhere(kind: Kind, allowed: set[tuple[str, str]]) -> None:
    damaged = damage(kind, GROWTH, EVIDENCE, "some key")
    assert damaged is not None
    before, after = sources(GROWTH), sources(damaged)
    changed = {(b, a) for b, a in zip(before, after, strict=True) if a != b}

    assert len(changed) == 1
    source_id, raw = next(iter(changed))[1]
    assert ((source_id or "").partition("#")[2], raw) in allowed
    assert [step.op for step in damaged.steps] == ["subtract", "divide"]


def test_a_wrong_citation_keeps_the_number() -> None:
    damaged = damage(Kind.CITATION, GROWTH, EVIDENCE, "some key")
    assert damaged is not None

    assert [raw for _, raw in sources(damaged)] == [raw for _, raw in sources(GROWTH)]
    assert sources(damaged) != sources(GROWTH)


def test_a_wrong_sign_and_a_wrong_scale() -> None:
    sign = damage(Kind.SIGN, GROWTH, EVIDENCE, "k")
    scale = damage(Kind.SCALE, GROWTH, EVIDENCE, "k")
    assert sign and scale

    assert sign.steps[0].args == [BEFORE, NOW]
    assert scale.steps[:2] == GROWTH.steps
    assert [a.raw for a in scale.steps[2].args] == ["#1", "100"]


def test_an_error_that_does_not_fit_is_not_made() -> None:
    share = Program(steps=[Step(op="divide", args=[NOW, BEFORE])], result_kind="ratio")
    assert damage(Kind.SIGN, share, EVIDENCE, "k") is None


def test_who_notices_which_error() -> None:
    found = {each.kind: each.noticed_by for each in seed("k", QUESTION, GROWTH, EVIDENCE)}

    assert found[Kind.CITATION] == "engine"  # the cell does not have this number
    assert found[Kind.SCALE] == "engine"  # a ratio is never multiplied by 100
    assert found[Kind.SIGN] == "question"  # earlier minus later
    assert found[Kind.YEAR] == "question"
    assert found[Kind.ROW] is None  # costs instead of revenue look fine


def test_damage_that_changes_nothing_is_not_an_error() -> None:
    zero = Program(steps=[Step(op="subtract", args=[NOW, NOW])], result_kind="number")
    kinds = {each.kind for each in seed("k", QUESTION, zero, EVIDENCE)}

    assert not kinds & {Kind.SIGN, Kind.SCALE}


def test_the_report_counts_each_kind() -> None:
    results = [Seeded(Kind.ROW, None), Seeded(Kind.ROW, "engine"), Seeded(Kind.SIGN, "question")]
    report = to_markdown({"dev": results}, {"dev": [("years",), (), ()]})

    assert "| dev | wrong row | 2 | 1 | 0 | 1 | 50.0% |" in report
    assert "| dev | wrong sign | 1 | 0 | 1 | 0 | 100.0% |" in report
    assert "| dev | 3 | 1 (33.3%) | 1 | 0 | 0 | 0 |" in report
