"""Reads the words of a PDF page with their places."""

import ctypes
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import pypdfium2 as pdfium
import pypdfium2.raw as raw

# Within a word, letters nearly touch. In font sizes.
LETTER_GAP = 0.2
NO_GAP = 0.05  # some programs write a space without width after each letter

LINE_HYPHEN = "\x02"  # how pdfium reports a hyphen at the end of a line


@dataclass
class Word:
    text: str
    x0: float
    x1: float
    y: float  # the baseline, from the bottom of the page
    size: float
    edge: float  # where its last digit ends, because a closing bracket or % hangs over


@dataclass(frozen=True)
class Rule:
    """A thin line drawn across the page."""

    x0: float
    x1: float
    y: float


@contextmanager
def open_pdf(content: bytes) -> Iterator[pdfium.PdfDocument]:
    pdf = pdfium.PdfDocument(content)
    try:
        yield pdf
    finally:
        pdf.close()


def rules_of(page: pdfium.PdfPage) -> list[Rule]:
    """The thin lines of a page. Many programs draw one line as several pieces that touch."""
    boxes = [_box_on_page(o) for o in page.get_objects([raw.FPDF_PAGEOBJ_PATH], max_depth=3)]
    pieces = sorted((round(y0), x0, x1) for x0, y0, x1, y1 in boxes if y1 - y0 < 4)
    rules: list[Rule] = []
    for y, x0, x1 in pieces:
        if rules and rules[-1].y == y and x0 - rules[-1].x1 < 1:
            rules[-1] = Rule(rules[-1].x0, max(rules[-1].x1, x1), y)
        else:
            rules.append(Rule(x0, x1, y))
    return [rule for rule in rules if rule.x1 - rule.x0 > 15]


def _box_on_page(item: pdfium.PdfObject) -> tuple[float, float, float, float]:
    """An embedded drawing has its own scale and place."""
    box: tuple[float, float, float, float] = item.get_bounds()
    drawing = item.container
    while drawing is not None:
        box, drawing = drawing.get_matrix().on_rect(*box), drawing.container
    return box


def words_of(page: pdfium.PdfPage) -> list[Word]:
    text = page.get_textpage()
    x, y = ctypes.c_double(), ctypes.c_double()
    # The box with the space around a letter. Without it, a narrow 1 seems to stand alone.
    box = raw.FS_RECTF()
    matrix = raw.FS_MATRIX()
    words: list[Word] = []
    open_word = space = False
    for i in range(text.count_chars()):
        letter = chr(raw.FPDFText_GetUnicode(text.raw, i)).replace(LINE_HYPHEN, "-")
        if letter.isspace() or not letter.isprintable():
            space = True
            continue
        raw.FPDFText_GetLooseCharBox(text.raw, i, box)
        raw.FPDFText_GetCharOrigin(text.raw, i, x, y)
        raw.FPDFText_GetMatrix(text.raw, i, matrix)
        if abs(matrix.b) > abs(matrix.a):  # text that runs up or down the margin
            open_word = False
            continue
        size = raw.FPDFText_GetFontSize(text.raw, i) * (abs(matrix.d) or 1)
        last = words[-1] if open_word else None
        if (
            last is None
            or abs(last.y - y.value) > 0.1 * size
            or not -size < box.left - last.x1 < LETTER_GAP * size
            or (space and not -0.15 * size < box.left - last.x1 < NO_GAP * size)
        ):
            last = Word("", box.left, box.right, y.value, size, box.right)
            words.append(last)
            open_word = True
        space = False
        last.text += letter
        last.x1 = max(last.x1, box.right)
        if letter not in ")%":
            last.edge = box.right
    return words
