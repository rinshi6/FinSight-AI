"""Every failure gets one main cause, in a fixed order."""

from typing import Any

import failures
import pytest
from app.evaluation.failures import Cause, cause, to_read
from app.evaluation.labels import Label

DOC = "EXMP/2023/page_10.pdf"
GOLD = "subtract(650, 500), divide(#0, 500)"


def program(text: str) -> list[str]:
    return [*text.replace("(", "( ").replace(")", " )").replace(",", "").split(), "EOF"]


def found(**changes: Any) -> Cause:
    row = {
        "outcome": "ok",
        "category": "wrong",
        "pages": [DOC],
        "program": program(GOLD),
        "sources": [f"{DOC}#table_1_c1", f"{DOC}#table_1_c2"],
    }
    gold = changes.pop("gold", GOLD)
    return cause(row | changes, Label("dev:q", gold, 0.3, {"table_1": ""}, ""), DOC)


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"outcome": "error", "pages": []}, Cause.API),
        ({"pages": ["OTHR/2023/page_1.pdf"]}, Cause.RETRIEVAL),
        ({"category": "no answer", "reason": "evidence_missing"}, Cause.ABSTENTION),
        ({"category": "no answer", "reason": "calculation_refused"}, Cause.INVALID),
        ({"category": "no answer", "reason": "no_usable_reply"}, Cause.INVALID),
        ({"category": "wrong scale"}, Cause.SCALE),
        ({"category": "wrong sign"}, Cause.SIGN),
        ({"program": program("subtract(650, 400), divide(#0, 400)")}, Cause.EVIDENCE),
        ({"program": program("subtract(650, 500)")}, Cause.OPERATION),
        ({"program": program("subtract(500, 650), divide(#0, 500)")}, Cause.ORDER),
        ({"program": program("subtract(650, 500), divide(#0, 650)")}, Cause.OTHER),
        ({}, Cause.OTHER),
    ],
)
def test_the_first_cause_that_applies(changes: dict[str, Any], expected: Cause) -> None:
    assert found(**changes) is expected


def test_signs_and_percent_marks_are_not_other_numbers() -> None:
    assert found(program=program("add(-650, 500%)")) is Cause.OPERATION


def test_a_whole_row_is_compared_by_its_row() -> None:
    gold = "table_average(revenue, none)"
    added = program("add(650, 500), divide(#0, const_2)")

    assert found(gold=gold, program=added) is Cause.OPERATION
    assert found(gold=gold, program=added, sources=[f"{DOC}#table_2_c1"]) is Cause.EVIDENCE


def test_a_hash_picks_what_is_read() -> None:
    causes = {f"dev:{i}": Cause.RETRIEVAL if i % 2 else Cause.SCALE for i in range(200)}
    picked = to_read(causes)

    assert len(set(picked)) == 60
    assert sum(causes[key] is Cause.RETRIEVAL for key in picked) == 15
    assert picked == to_read(dict(reversed(causes.items())))
    assert picked[:15] != sorted(picked[:15])


def test_a_note_overrules_the_code_and_must_belong_to_a_failure() -> None:
    causes = {"dev:a": Cause.EVIDENCE, "dev:b": Cause.SIGN}
    note = {"key": "dev:a", "cause": "annotation problem", "note": "the label is wrong"}
    assert failures.combine(causes, [note]) == [
        {
            "key": "dev:a",
            "cause": "annotation problem",
            "found_by_code": "wrong evidence",
            "note": "the label is wrong",
        },
        {"key": "dev:b", "cause": "sign"},
    ]
    with pytest.raises(ValueError, match="dev:c"):
        failures.combine(causes, [note | {"key": "dev:c"}])
    with pytest.raises(ValueError, match="bad luck"):
        failures.combine(causes, [note | {"cause": "bad luck"}])
