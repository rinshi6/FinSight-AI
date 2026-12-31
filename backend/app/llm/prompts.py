"""Prompts live in versioned files, such as app/prompts/plan_program.v1.md.

A stored result names its prompt version. So a file never changes once it was used: a new
wording gets a new version. checksums.json lets a test notice a changed file.
"""

from dataclasses import dataclass
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / "prompts"


@dataclass(frozen=True)
class Prompt:
    version: str  # "plan_program.v1"
    text: str


def load_prompt(version: str) -> Prompt:
    return Prompt(version, (FOLDER / f"{version}.md").read_text(encoding="utf-8").strip())
