"""Rebuilds lines, text columns and tables from the places of the words on a page.

A table is a run of lines that end in numbers. Its columns are the numbers that end at the same
place, and the lines above it give the headers. All distances are in font sizes or points.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from itertools import groupby

from app.ingestion.pdf_words import Rule, Word

VALUE = re.compile(
    r"[($€£+-]*(?:\d{1,3}(?:,\d{3})+|\d+)?(?:\.\d+)?[)%]*|[—\u2013-]+%?|N/?[AM]", re.IGNORECASE
)
YEAR = re.compile(r"(?:19|20)\d\d")
OPENING = {"$", "€", "£", "(", "$(", "-"}
CLOSING = {")", "%", ")%"}
DASHES = {"-", "\u2013", "—"}
UNITS = {"years", "year", "months", "days", "bps", "x"}
NOTE_MARK = re.compile(r"(?:,?\([a-z0-9]{1,2}\))+|[a-z0-9*†‡]{1,2}")

GOES_ON = re.compile(r"\(?[a-z]|\d+, |$")  # how the second line of a label starts
UNFINISHED = re.compile(r"(?:[,;—\u2013-]|\b(?:and|or|of|to|in|at|for|from|by|the))$")

SCALE_NOTE = re.compile(r"\((?:\$|in |dollars|amounts|unaudited)", re.I)

SEGMENT_GAP = 1.0  # a wider gap separates two cells
HEADER_GAP = 0.5  # headers stand closer together than cells
LABEL_LINES = 5  # lines without numbers in a row before a table is over
HEADER_LINES = 6

Table = tuple[tuple[str, ...], ...]  # the first row holds the headers


def join(texts: Iterable[str]) -> str:
    """Join words, and close a word that was cut at the end of a line."""
    return re.sub(r"(?<=\w)- (?=\w)(?!and\b|or\b)", "-", " ".join(t for t in texts if t))


@dataclass(frozen=True)
class Line:
    words: tuple[Word, ...]

    @property
    def text(self) -> str:
        return join(w.text for w in self.words)

    @property
    def y(self) -> float:
        return self.words[0].y

    @property
    def size(self) -> float:
        return max(w.size for w in self.words)


@dataclass(frozen=True)
class Layout:
    blocks: tuple[Line | Table, ...]  # in reading order

    @property
    def tables(self) -> tuple[Table, ...]:
        return tuple(b for b in self.blocks if not isinstance(b, Line))

    @property
    def lines(self) -> tuple[Line, ...]:
        return tuple(b for b in self.blocks if isinstance(b, Line))


@dataclass
class Value:
    text: str
    x0: float
    edge: float


@dataclass
class Row:
    """One line, split into what stands before its numbers and the numbers at its end."""

    line: Line
    label: list[Word]
    values: list[Value] = field(default_factory=list)


@dataclass
class Column:
    x0: float
    edge: float


def read_layout(words: list[Word], rules: Sequence[Rule] = ()) -> Layout:
    blocks: list[Line | Table] = []
    for region in _text_columns(_lines(words)):
        blocks += _read_region([_row(line) for line in region], rules)
    return Layout(tuple(blocks))


def _lines(words: list[Word]) -> list[Line]:
    groups: list[list[Word]] = []
    for word in sorted(words, key=lambda w: -w.y):
        if groups and groups[-1][0].y - word.y <= 0.2 * word.size:
            groups[-1].append(word)
        else:
            groups.append([word])
    kept: list[Line] = []
    for i, group in enumerate(groups):
        below = groups[i + 1] if i + 1 < len(groups) else []
        line: list[Word] = []
        for word in sorted(group, key=lambda w: w.x0):
            # Some files draw bold words twice, almost at the same place.
            twice = any(w.text == word.text and word.x0 - w.x0 < 1 for w in line)
            if not twice and not _is_raised(word, below):
                line.append(word)
        if line:
            kept.append(Line(tuple(line)))
    return kept


def _is_raised(word: Word, below: list[Word]) -> bool:
    """A small mark such as (a), which points to a note."""
    return bool(NOTE_MARK.fullmatch(word.text)) and any(
        word.size < 0.75 * w.size and word.y - w.y < 0.7 * w.size for w in below
    )


def _segments(words: Sequence[Word], gap: float = SEGMENT_GAP) -> list[list[Word]]:
    parts: list[list[Word]] = []
    for word in words:
        if parts and word.x0 - parts[-1][-1].x1 <= gap * word.size:
            parts[-1].append(word)
        else:
            parts.append([word])
    return parts


def _text_columns(lines: list[Line]) -> list[list[Line]]:
    """Split a page with two columns of text at the gap between them."""
    start = _second_column(lines)
    if start is None:
        return [lines]
    regions: list[list[Line]] = []
    for whole, group in groupby(
        zip(_whole_lines(lines, start), lines, strict=True), lambda g: g[0]
    ):
        part = [line for _, line in group]
        if whole or not _reaches(part, start):
            regions.append(part)
            continue
        for right in (False, True):
            sides = [tuple(w for w in line.words if (w.x0 >= start - 3) is right) for line in part]
            regions.append([Line(side) for side in sides if side])
    return [region for region in regions if region]


def _reaches(lines: list[Line], start: float) -> bool:
    """Text on the left fills its column. The labels of a table end much earlier."""
    left = [[w for w in line.words if w.x0 < start - 3] for line in lines]
    ends = [side[-1].x1 for side in left if side]
    if not ends:
        return True
    edge = min(side[0].x0 for side in left if side)
    return sum(end > edge + 0.7 * (start - edge) for end in ends) >= 0.4 * len(ends)


def _whole_lines(lines: list[Line], start: float) -> list[bool]:
    """Which lines go over the whole page, although it has two columns of text."""
    kinds: list[bool | None] = []
    for line in lines:
        right = [w for w in line.words if w.x0 >= start - 3]
        if any(p[0].x0 < start - 3 and p[-1].x1 > start for p in _segments(line.words)):
            kinds.append(True)
        elif not right or len(right) == len(line.words):
            kinds.append(None)  # one side only, so the neighbours decide
        else:
            kinds.append(right[0].x0 > start + 25)
    known = [i for i, kind in enumerate(kinds) if kind is not None]
    # One or two such lines are numbers beside text. More are a table over the whole page.
    for whole, run in groupby(known, lambda i: kinds[i]):
        places = [*run]
        if whole and len(places) >= 3:
            for i in range(places[0], places[-1] + 1):
                kinds[i] = True
        elif whole:
            for i in places:
                kinds[i] = len(_segments(lines[i].words)) == 1
    return [bool(kind) for kind in kinds]


def _second_column(lines: list[Line]) -> float | None:
    if not lines:
        return None
    left = min(line.words[0].x0 for line in lines)
    width = max(w.x1 for line in lines for w in line.words) - left
    starts: dict[int, int] = defaultdict(int)
    for line in lines:
        for part in _segments(line.words):
            words_only = [w for w in part if w.text[0].isalpha()]
            if 0.3 < (part[0].x0 - left) / width < 0.7 and len(words_only) >= 2:
                starts[round(part[0].x0)] += 1
    # Some lines are indented, so count what starts close to the right of each place.
    near = {x: sum(n for other, n in starts.items() if 0 <= other - x <= 20) for x in starts}
    best = max(near, key=lambda x: near[x], default=None)
    return best if best is not None and near[best] >= 6 else None


def _row(line: Line) -> Row:
    parts = _segments(line.words)
    first = len(parts)
    while first and _is_value(parts[first - 1][0]) and all(map(_fits_value, parts[first - 1])):
        first -= 1
    label = [w for part in parts[:first] for w in part]
    numbers = parts[first:]
    # A sign can stand closer to the end of a long label than to its own number.
    if numbers and "$" in (w.text for w in label[-2:]):
        k = len(label) - [w.text for w in reversed(label)].index("$") - 1
        if all(_is_value(w) for w in label[k:]):
            label, numbers = label[:k], [label[k:], *numbers]
    row = Row(line, label)
    opening: Word | None = None
    for part in numbers:
        for k, word in enumerate(part):
            last = row.values[-1] if row.values else None
            if word.text in UNITS and last:
                last.text += f" {word.text}"
                last.edge = word.edge
            elif word.text in CLOSING and last:
                last.text += word.text
            elif (
                last and k and (word.text in DASHES or part[k - 1].text in DASHES) and len(part) > 2
            ):
                last.text += f" {word.text}"  # a range such as 2.5% - 4.8%
                last.edge = word.edge
            elif word.text in OPENING and word is not part[-1]:
                opening = opening or word
            elif word.text in OPENING - DASHES:
                opening = word
            else:
                text = f"{opening.text} {word.text}" if opening else word.text
                row.values.append(Value(text, (opening or word).x0, word.edge))
                opening = None
    if not row.values:  # a sign alone
        row.label = [*line.words]
    return row


def _is_value(word: Word) -> bool:
    return bool(VALUE.fullmatch(word.text))


def _fits_value(word: Word) -> bool:
    return _is_value(word) or word.text in UNITS


def _read_region(rows: list[Row], rules: Sequence[Rule]) -> list[Line | Table]:
    left = min((row.line.words[0].x0 for row in rows), default=0)
    for row in rows:
        if not row.label and row.values and row.values[0].x0 < left + 15:
            row.label = [row.line.words[0]]  # a year or number that names the row
            row.values = row.values[1:]
    blocks: list[Line | Table] = []
    done = 0
    while (found := _next_table(rows, done)) is not None:
        start, end = found
        while start < end and (_is_year_row(rows[start], 1) or _is_scale_note(rows[start])):
            start += 1
        columns = _columns(rows[start:end])
        top = _header_start(rows, done, start, end, columns)
        blocks += [row.line for row in rows[done:top]]
        while start > top and _is_section(rows[start - 1], columns):
            start -= 1
        blocks.append(_table(rows[top:start], rows[start:end], columns, rules))
        done = end
    return blocks + [row.line for row in rows[done:]]


def _next_table(rows: list[Row], start: int) -> tuple[int, int] | None:
    while start < len(rows):
        if not rows[start].values:
            start += 1
            continue
        end = last = start + 1
        while end < len(rows) and end - last < LABEL_LINES and _continues(rows, start, last, end):
            end += 1
            if rows[end - 1].values:
                last = end
        counts = [len(row.values) for row in rows[start:last] if not _is_year_row(row, 1)]
        counts = [count for count in counts if count]
        if (len(counts) >= 2 and sum(counts) >= 4) or len(counts) >= 3:
            return start, last
        start = last
    return None


def _continues(rows: list[Row], start: int, last: int, end: int) -> bool:
    row, above = rows[end], rows[end - 1]
    if above.line.y - row.line.y > 3.5 * row.line.size:
        return False
    if row.values:
        # Years in the middle are the headers of the next table.
        return not _is_year_row(row) or all(_is_year_row(r) for r in rows[start:last])
    # A long label may reach into the first column, but a sentence goes on to the last one.
    return row.label[-1].x1 < max(value.x0 for r in rows[start:last] for value in r.values)


def _is_year_row(row: Row, at_least: int = 2) -> bool:
    return len(row.values) >= at_least and all(YEAR.fullmatch(value.text) for value in row.values)


def _columns(rows: list[Row]) -> list[Column]:
    body = [row for row in rows if not _is_year_row(row)]
    columns: list[Column] = []
    for value in sorted((v for row in body for v in row.values), key=lambda v: v.edge):
        if columns and value.edge - columns[-1].edge <= 6:
            columns[-1].edge = value.edge
            columns[-1].x0 = min(columns[-1].x0, value.x0)
        else:
            columns.append(Column(value.x0, value.edge))
    return _merged(columns, body)


def _merged(columns: list[Column], body: list[Row]) -> list[Column]:
    """Join places that overlap and never hold two values in one row, such as 3.1% and 7 years."""
    merged = columns[:1]
    for column in columns[1:]:
        last = merged[-1]
        pairs = ([_nearest(v, columns) for v in row.values] for row in body)
        side_by_side = any(
            any(last.x0 <= columns[k].x0 and columns[k].edge <= last.edge for k in pair)
            and any(columns[k] is column for k in pair)
            for pair in pairs
        )
        if column.x0 < last.edge and not side_by_side:
            merged[-1] = Column(min(last.x0, column.x0), column.edge)
        else:
            merged.append(column)
    return merged


def _nearest(value: Value, columns: list[Column]) -> int:
    return min(range(len(columns)), key=lambda k: abs(columns[k].edge - value.edge))


def _header_start(rows: list[Row], first: int, start: int, end: int, columns: list[Column]) -> int:
    top = start
    numbers = columns[0].x0
    labels = min((row.label[0].x0 for row in rows[start:end] if row.label), default=numbers)
    for i in range(start - 1, max(first, start - HEADER_LINES) - 1, -1):
        row, below = rows[i], rows[i + 1]
        if row.line.y - below.line.y > 2.5 * row.line.size:
            break
        parts = _segments(row.line.words)
        if any(
            (p[0].x0 < numbers - 20 and p[-1].x1 > columns[0].edge + 15)
            or (p[0].x0 < labels + 20 and p[-1].x1 > numbers)
            for p in parts
        ):
            break  # a sentence or a title
        if _is_over_numbers(parts[-1], columns) or SCALE_NOTE.match(row.line.text):
            top = i
    return top


def _is_over_numbers(words: Sequence[Word], columns: list[Column]) -> bool:
    return words[-1].x1 > min(columns[0].x0, columns[0].edge - 20)


def _is_scale_note(row: Row) -> bool:
    return bool(SCALE_NOTE.match(row.line.text)) and len(_segments(row.line.words)) == 1


def _is_section(row: Row, columns: list[Column]) -> bool:
    return not _is_over_numbers(row.line.words, columns) and not SCALE_NOTE.match(row.line.text)


def _table(
    headers: list[Row], body: list[Row], columns: list[Column], rules: Sequence[Rule]
) -> Table:
    title: list[str] = []
    names: list[list[str]] = [[] for _ in columns]
    for row in headers:
        parts = _segments(row.line.words, HEADER_GAP)
        if row.values:
            parts = [*_segments(row.label), *([w] for w in row.line.words if w not in row.label)]
        above = [p for p in parts if _is_over_numbers(p, columns) and not _is_scale_note(row)]
        title += [w.text for part in parts if part not in above for w in part]
        for part, span in zip(above, _spans(above, columns, rules), strict=True):
            for k in span:
                names[k].append(join(w.text for w in part))
    rows = [(join(title), *(join(name) for name in names))]
    waiting: list[str] = []
    for row in body:
        label = join(w.text for w in row.label)
        before = waiting[-1] if waiting else rows[-1][0]
        goes_on = bool(GOES_ON.match(label) or UNFINISHED.search(before))
        if waiting and not goes_on:
            rows.append((join(waiting), *("" for _ in columns)))
            waiting = []
        if not row.values:
            if not waiting and len(rows) > 1 and (GOES_ON.match(label) or before.endswith(";")):
                rows[-1] = (join([rows[-1][0], label]), *rows[-1][1:])
            else:
                waiting.append(label)
            continue
        cells = ["" for _ in columns]
        for value in row.values:
            k = _nearest(value, columns)
            cells[k] = f"{cells[k]} {value.text}".strip()
        rows.append((join([*waiting, label]), *cells))
        waiting = []
    return tuple(rows)


def _spans(
    parts: list[list[Word]], columns: list[Column], rules: Sequence[Rule]
) -> list[Sequence[int]]:
    """Which columns each header stands over.

    Reports draw a line under a header that counts for several columns. Some draw it in pieces,
    and then, as without any lines, the header stands in the middle of its columns.
    """
    spans: list[Sequence[int]] = []
    middles = [(part[0].x0 + part[-1].x1) / 2 for part in parts]
    for part, middle in zip(parts, middles, strict=True):
        x0, x1, y = part[0].x0, part[-1].x1, part[0].y
        under = [
            r
            for r in rules
            if 0 <= y - r.y < 0.8 * part[0].size
            and r.x0 < x1
            and r.x1 > x0
            and r.x0 > columns[0].x0 - 40  # not the line under the whole header
        ]
        if line := next((r for r in under if r.x0 <= x0 + 1 and r.x1 >= x1 - 1), None):
            covered = [k for k, c in enumerate(columns) if line.x0 < (c.x0 + c.edge) / 2 < line.x1]
            if covered:
                spans.append(covered)
                continue
        near = [
            k
            for k, column in enumerate(columns)
            if min(middles, key=lambda m: abs(m - (column.x0 + column.edge) / 2)) == middle
        ]
        several = bool(under) or not rules
        options = [range(a, b + 1) for a in near for b in near if a == b or (a < b and several)]
        distances = {span: _distance(part, middle, span, columns) for span in options}
        # Equal within a few points is equal. The longest span then wins.
        closest = min(distances.values(), default=0) + (8 if several else 0)
        spans.append(max((s for s in options if distances[s] <= closest), key=len, default=()))
    return spans


def _distance(part: list[Word], middle: float, span: range, columns: list[Column]) -> float:
    first, last = columns[span[0]], columns[span[-1]]
    off_centre = abs(middle - (first.x0 + last.edge) / 2)
    return min(off_centre, abs(part[-1].edge - last.edge)) if len(span) == 1 else off_centre
