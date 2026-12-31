"""Damaged dashes on the real pages, with the original table as the reference (AC-9)."""

import re
from collections import Counter
from decimal import Decimal

import pytest
from app.ingestion.finqa import FinQA
from app.normalization.numbers import NoValue
from app.normalization.pages import build_page

pytestmark = pytest.mark.dataset


def test_false_years_have_no_value_and_real_numbers_survive(finqa: FinQA) -> None:
    results: Counter[str] = Counter()
    survivors = []
    for raw in finqa.pages.values():
        if [len(row) for row in raw.table] != [len(row) for row in raw.table_ori]:
            continue  # no cell-by-cell reference
        cells = {cell.id: cell for unit in build_page(raw).evidence for cell in unit.cells}
        for i, row in enumerate(raw.table):
            for j, text in enumerate(row):
                if i == 0 or j == 0 or not re.fullmatch(r"(\$ )?(2013|2014)", text):
                    continue
                cell = cells[f"{raw.document_id}#table_{i}_c{j}"]
                if re.search(r"\d", raw.table_ori[i][j]):
                    assert cell.value is not None, cell.id
                    assert cell.value.value == Decimal(text.removeprefix("$ "))
                    survivors.append(raw.table_ori[i][j])
                else:
                    assert (cell.value, cell.no_value_reason) == (None, NoValue.DASH), cell.id
                    results["dash"] += 1

    assert results["dash"] == 1002
    assert len(survivors) == 4
    assert {"$2,013", "$2,014"} <= {text.replace(" ", "") for text in survivors}


def test_evidence_ids_are_unique_and_text_is_unchanged(finqa: FinQA) -> None:
    for raw in finqa.pages.values():
        evidence = build_page(raw).evidence
        sentences = [*raw.pre_text, *raw.post_text]
        assert len({unit.id for unit in evidence}) == len(evidence)
        for unit in evidence:
            kind, index = unit.id.removeprefix(f"{raw.document_id}#").split("_")
            source = sentences[int(index)] if kind == "text" else " | ".join(raw.table[int(index)])
            assert unit.text == source
            for number in unit.numbers:
                assert unit.text[number.start :].startswith(number.raw)
