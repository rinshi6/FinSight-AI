"""Turns a raw page into evidence: sentences and table rows with IDs and typed numbers.

Two things need more than the cell itself. A "2014" may be a damaged dash, which only the
original table can settle. And a scale such as "in millions" stands somewhere else on the
page. When the page does not settle a question, the answer is unknown, never a guess.
"""

import re
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Literal

from app.ingestion.finqa import RawPage
from app.normalization.numbers import SCALES, NoValue, Number, find_numbers, read_cell

CELL_SEPARATOR = " | "
SENTENCES_BEFORE_TABLE = 3

SCALE_WORD = re.compile(r"\b(thousand|million|billion)s\b")
# In a sentence the word alone proves little: "millions of customers" is not a scale.
SCALE_PHRASE = re.compile(
    r"\bin\s?\$?\s(?:\w+\s)?(thousand|million|billion)s\b"
    r"|\(\s(?:\$\s)?(thousand|million|billion)s\b"
    r"|\b(thousand|million|billion)s\sof\s(?:u\.?s\.?\s\.?\s?)?dollars\b"
)
# Words that show the scale does not hold for everything it seems to cover.
PARTIAL = re.compile(r"\bexcept|\bper\b|\bshares\b")
RARELY_SCALED = re.compile(
    r"\bper\b|\bshares?\b|\bunits\b|\bdays\b|\bratios?\b|\brates?\b|\bnumber\b"
)


@dataclass(frozen=True)
class TableCell:
    id: str  # "ADI/2009/page_49.pdf#table_1_c2"
    row_label: str
    column_label: str
    raw: str
    value: Number | None
    no_value_reason: NoValue | None


@dataclass(frozen=True)
class EvidenceUnit:
    id: str  # "ADI/2009/page_49.pdf#text_1"
    kind: Literal["text", "table_row"]
    text: str  # never changed; table cells are joined with " | "
    numbers: tuple[Number, ...]
    cells: tuple[TableCell, ...] = ()


@dataclass(frozen=True)
class Page:
    raw: RawPage
    evidence: tuple[EvidenceUnit, ...]


@dataclass(frozen=True)
class Scale:
    multiplier: Decimal
    source: str  # evidence ID


def build_page(raw: RawPage) -> Page:
    sentences = [
        EvidenceUnit(f"{raw.document_id}#text_{i}", "text", text, tuple(find_numbers(text)))
        for i, text in enumerate((*raw.pre_text, *raw.post_text))
    ]
    before, after = sentences[: len(raw.pre_text)], sentences[len(raw.pre_text) :]
    table_scale = _table_scale(raw, before[-SENTENCES_BEFORE_TABLE:])
    rows = [_build_row(raw, i, table_scale) for i in range(len(raw.table))]
    # Filler such as "." is left out after numbering, so the other IDs still match FinQA's.
    return Page(raw, tuple(u for u in (*before, *rows, *after) if re.search(r"\w", u.text)))


def _build_row(raw: RawPage, i: int, table_scale: Scale | None) -> EvidenceUnit:
    row_id = f"{raw.document_id}#table_{i}"
    row, header = raw.table[i], raw.table[0]
    cells: list[TableCell] = []
    numbers: list[Number] = []
    offset = 0
    for j, text in enumerate(row):
        value = read_cell(text)
        if isinstance(value, Number) and value.may_be_dash:
            value = _check_against_original(raw, i, j, value)
        if isinstance(value, Number):
            if i > 0 and j > 0:
                value = _with_scale(value, row_id, row[0], header[j], raw, table_scale)
            found = [value]
        else:
            # A dash is not a number. Other cells may still hold several, or words around one.
            found = find_numbers(text) if value in (NoValue.TEXT, NoValue.SEVERAL) else []
        numbers += [replace(number, start=offset + number.start) for number in found]
        offset += len(text) + len(CELL_SEPARATOR)
        cells.append(
            TableCell(
                id=f"{row_id}_c{j}",
                row_label=row[0],
                column_label=header[j],
                raw=text,
                value=value if isinstance(value, Number) else None,
                no_value_reason=value if isinstance(value, NoValue) else None,
            )
        )
    text = CELL_SEPARATOR.join(row)
    return EvidenceUnit(row_id, "table_row", text, tuple(numbers), tuple(cells))


def _check_against_original(raw: RawPage, i: int, j: int, value: Number) -> Number | NoValue:
    """Decide what a possible dash really was, using the table before it was cleaned."""
    table, original = raw.table, raw.table_ori
    if [len(row) for row in table] == [len(row) for row in original]:
        candidates = [original[i]]
    else:
        # The rows do not line up, so look for rows whose other cells have the same digits.
        expected = [_digits(text) for text in table[i]]
        maybe = [_may_be_dash(text) for text in table[i]]
        candidates = [
            row
            for row in original
            if len(row) == len(expected)
            and all(maybe[k] or _digits(row[k]) == expected[k] for k in range(1, len(row)))
        ]
    answers = {_digits(row[j]) for row in candidates}
    if answers == {""}:
        return NoValue.DASH
    if answers == {_digits(table[i][j])}:
        return replace(value, may_be_dash=False)
    return NoValue.UNCLEAR


def _may_be_dash(text: str) -> bool:
    value = read_cell(text)
    return isinstance(value, Number) and value.may_be_dash


def _digits(text: str) -> str:
    """The digits of a number, without the repeat that FinQA adds in brackets."""
    text = re.sub(r"<[^>]+>", "", text)
    without_repeat = re.sub(r"\([^()]*\)", "", text)
    return re.sub(r"[^\d.]", "", without_repeat) or re.sub(r"[^\d.]", "", text)


def _table_scale(raw: RawPage, before: list[EvidenceUnit]) -> Scale | None:
    """The scale of the whole table, from its first header cell or the text just above it."""
    title = raw.table[0][0]
    if words := set(SCALE_WORD.findall(title)):
        return _only(words, title, f"{raw.document_id}#table_0")
    found = [(unit, _phrases(unit.text)) for unit in before]
    found = [(unit, words) for unit, words in found if words]
    if len({word for _, words in found for word in words}) != 1:
        return None
    unit, words = found[-1]
    return _only(words, unit.text, unit.id)


def _phrases(text: str) -> set[str]:
    return {word for groups in SCALE_PHRASE.findall(text) for word in groups if word}


def _only(words: set[str], text: str, source: str) -> Scale | None:
    if len(words) != 1 or PARTIAL.search(text):
        return None
    return Scale(SCALES[next(iter(words))], source)


def _with_scale(
    value: Number,
    row_id: str,
    row_label: str,
    column_label: str,
    raw: RawPage,
    table_scale: Scale | None,
) -> Number:
    """Add the most specific scale: the cell's own, then its labels, then the table's."""
    if value.unit_multiplier is not None:
        return replace(value, unit_source=row_id)
    if value.is_percent or re.search(r"%|\bpercent", f"{row_label} {column_label}"):
        return value
    if value.currency is None and 1900 <= value.value < 2100 and value.value % 1 == 0:
        return value  # may be a year
    in_row, in_column = (set(SCALE_WORD.findall(label)) for label in (row_label, column_label))
    if words := in_row | in_column:
        if len(words) > 1 or re.search(r"\bexcept", row_label + column_label):
            return value
        source = row_id if in_row else f"{raw.document_id}#table_0"
        return replace(value, unit_multiplier=SCALES[words.pop()], unit_source=source)
    if table_scale is None or RARELY_SCALED.search(f"{row_label} {column_label}"):
        return value
    return replace(value, unit_multiplier=table_scale.multiplier, unit_source=table_scale.source)
