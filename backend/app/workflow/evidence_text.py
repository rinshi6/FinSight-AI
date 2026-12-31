"""A page as text for the model. Each line starts with the ID that the model must cite."""

import re
from collections.abc import Iterable

from app.normalization.pages import EvidenceUnit

# A document could try to end its own block and continue as if it were the user.
BLOCK_TAG = re.compile(r"</?\s*(?:page|question)\b[^>]*>", re.IGNORECASE)


def page_text(evidence: Iterable[EvidenceUnit]) -> str:
    """Lines such as "[table_1] revenue | c1: $ 650 | c2: $ 500"."""
    return "\n".join(f"[{_short(unit.id)}] {_content(unit)}" for unit in evidence)


def user_message(question: str, evidence: Iterable[EvidenceUnit]) -> str:
    """The question and the page, in blocks that their content cannot close."""
    return (
        f"<question>\n{without_tags(question)}\n</question>\n<page>\n{page_text(evidence)}\n</page>"
    )


def without_tags(text: str) -> str:
    return BLOCK_TAG.sub("[removed]", text)


def _short(evidence_id: str) -> str:
    return evidence_id.partition("#")[2]


def _content(unit: EvidenceUnit) -> str:
    if not unit.cells:
        return without_tags(unit.text)
    label, *cells = unit.cells
    values = [f"{cell.id.rpartition('_')[2]}: {cell.raw}" for cell in cells]
    return without_tags(" | ".join([label.raw, *values]))
