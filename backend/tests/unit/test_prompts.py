"""A prompt that was used never changes, because stored results name its version."""

import hashlib
import json

from app.llm.prompts import FOLDER, load_prompt


def test_no_prompt_changed_without_a_new_version() -> None:
    stored = json.loads((FOLDER / "checksums.json").read_text(encoding="utf-8"))
    actual = {
        file.stem: hashlib.sha256(load_prompt(file.stem).text.encode()).hexdigest()
        for file in FOLDER.glob("*.md")
    }

    assert actual == stored, "Add a new version, such as v2, and its checksum"
