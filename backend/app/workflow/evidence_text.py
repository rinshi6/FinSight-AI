"""A page as text for the model. Each line starts with the ID that the model must cite."""

import re
from collections.abc import Iterable, Mapping

from app.normalization.pages import EvidenceUnit

# A document could try to end its own block and continue as if it were the user.
BLOCK_TAG = re.compile(r"</?\s*(?:page|question|refused_plan)\b[^>]*>", re.IGNORECASE)


def page_text(evidence: Iterable[EvidenceUnit]) -> str:
    """Lines such as "[table_1] revenue | c1: $ 650 | c2: $ 500"."""
    return "\n".join(f"[{_short(unit.id)}] {_content(unit)}" for unit in evidence)


def pages_text(pages: Mapping[str, Iterable[EvidenceUnit]]) -> str:
    """Several pages by document ID. The second page starts with "[p2] " and its document ID."""
    lines = []
    for number, (document_id, evidence) in enumerate(pages.items(), start=1):
        lines.append(f"[p{number}] {without_tags(document_id)}")
        lines += [f"[p{number}.{_short(unit.id)}] {_content(unit)}" for unit in evidence]
    return "\n".join(lines)


def user_message(question: str, evidence: Iterable[EvidenceUnit]) -> str:
    """The question and the page, in blocks that their content cannot close."""
    return in_blocks(question, page_text(evidence))


def in_blocks(question: str, page: str) -> str:
    return f"<question>\n{without_tags(question)}\n</question>\n<page>\n{page}\n</page>"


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
