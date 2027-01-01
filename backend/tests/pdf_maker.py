"""Writes small PDFs for the tests, with each text at a chosen place."""

from collections.abc import Sequence
from dataclasses import dataclass

# Widths of Helvetica in thousandths of the font size, for the characters that stand in cells.
WIDTHS = {**dict.fromkeys("0123456789$", 556), **dict.fromkeys(",. ", 278), "(": 333, ")": 333}
WIDTHS |= {"%": 889, "-": 333}


@dataclass(frozen=True)
class Put:
    x: float
    y: float  # from the bottom, like in a PDF
    text: str
    size: float = 9
    space: float = 0  # added to the width of each space


@dataclass(frozen=True)
class Draw:
    """A thin line."""

    x0: float
    x1: float
    y: float


def right(edge: float, y: float, text: str, size: float = 9) -> Put:
    """A number whose last digit ends at the edge. A bracket or % after it hangs over."""
    digits = text.rstrip(")%")
    return Put(edge - sum(WIDTHS[c] for c in digits) * size / 1000, y, text, size)


def make_pdf(*pages: Sequence[Put | Draw], in_form: bool = False) -> bytes:
    """With in_form, each page is one embedded drawing at half its size, as some programs do."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    kids = []
    for page in pages:
        stream, form = b"\n".join(_show(put) for put in page), b""
        if in_form:
            stream = b"2 0 0 2 0 0 cm\n" + stream
            objects.append(
                b"<< /Type /XObject /Subtype /Form /BBox [0 0 1224 1584] /Length %d"
                b" /Resources << /Font << /F1 3 0 R >> >> >>\nstream\n%s\nendstream"
                % (len(stream), stream)
            )
            form = b" /XObject << /X1 %d 0 R >>" % len(objects)
            stream = b"q 0.5 0 0 0.5 0 0 cm /X1 Do Q"
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents %d 0 R"
            b" /Resources << /Font << /F1 3 0 R >>%s >> >>" % (len(objects), form)
        )
        kids.append(b"%d 0 R" % len(objects))
    objects[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(kids), len(kids))
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    table = b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return out + (
        b"xref\n0 %d\n0000000000 65535 f \n%strailer\n<< /Size %d /Root 1 0 R >>\n"
        b"startxref\n%d\n%%%%EOF\n" % (len(objects) + 1, table, len(objects) + 1, len(out))
    )


def _show(put: Put | Draw) -> bytes:
    if isinstance(put, Draw):
        return b"%g %g %g 0.5 re f" % (put.x0, put.y, put.x1 - put.x0)
    text = put.text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
    return b"BT /F1 %g Tf %g Tw %g %g Td (%s) Tj ET" % (
        put.size,
        put.space,
        put.x,
        put.y,
        text.encode("latin-1"),
    )
