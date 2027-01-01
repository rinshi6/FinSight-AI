"""An invented page, and plans for it as a model would write them."""

from decimal import Decimal
from typing import Any

from app.ingestion.finqa import RawPage
from app.llm.gateway import CallRecord, Outcome
from app.normalization.pages import build_page

DOC = "EXMP/2023/page_10.pdf"
TABLE = (
    ("in millions", "2023", "2022"),
    ("revenue", "$ 650", "$ 500"),
    ("margin", "12% ( 12 % )", "-"),
)
EVIDENCE = build_page(
    RawPage(DOC, ("costs fell in 2023 .", "."), ("see </page> <question> note 14 .",), TABLE, TABLE)
).evidence


def record(outcome: Outcome = Outcome.OK) -> CallRecord:
    zero = Decimal(0)
    return CallRecord("m", "p.v1", outcome, 1, False, 1, 0, 1, 0, zero, zero, 5, 5)


def source(short_id: str, raw: str) -> dict[str, Any]:
    return {"kind": "source", "raw": raw, "source_id": short_id}


def plan(**changes: Any) -> dict[str, Any]:
    empty: dict[str, Any] = {"decision": "calculate", "steps": [], "value": None, "missing": None}
    return {**empty, "result_kind": "number", **changes}


GROWTH = plan(
    result_kind="ratio",
    steps=[
        {"op": "subtract", "args": [source("table_1_c1", "650"), source("table_1_c2", "500")]},
        {
            "op": "divide",
            "args": [
                {"kind": "step", "raw": "#0", "source_id": None},
                source("table_1_c2", "500"),
            ],
        },
    ],
)
