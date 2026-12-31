"""The text that is searched. It is only for finding a unit, never for answering.

"revenue | $ 650 | $ 500" does not say which year is which, so every value gets its column
header. What the page does not say is left out.
"""

import hashlib

from app.normalization.numbers import SCALES
from app.normalization.pages import CELL_SEPARATOR, EvidenceUnit

WORDS = {multiplier: word for word, multiplier in SCALES.items()}


def search_text(unit: EvidenceUnit) -> str:
    if not unit.cells:
        return unit.text
    label, *values = unit.cells
    if unit.id.endswith("#table_0"):
        parts = [cell.raw for cell in unit.cells]
    else:
        # The first header cell is the title of the table, often "in millions".
        parts = [label.column_label, label.raw]
        for cell in values:
            named = f"{cell.column_label}: {cell.raw}" if cell.column_label else cell.raw
            parts.append(named if cell.raw else "")
    text = CELL_SEPARATOR.join(part for part in parts if part)
    scales = {cell.value.unit_multiplier for cell in values if cell.value} - {None}
    for word in sorted(WORDS[scale] for scale in scales if scale is not None):
        if word not in text:
            text += f"{CELL_SEPARATOR}in {word}s"
    return text


def content_hash(text: str) -> str:
    """Equal texts have the same hash, so they share one embedding."""
    return hashlib.sha256(text.encode()).hexdigest()
