"""Prepare the dataset with one command: uv run python scripts/dataset.py

1. Downloads FinQA into data/raw/ (109 MB) and checks every file. Correct files are kept.
2. Writes data/processed/: pages and questions, which the model may see, and labels, which
   it may not. Each file has one JSON record per line.
"""

import json
import sys
from collections.abc import Iterable
from dataclasses import is_dataclass
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.evaluation.labels import LABELLED_SPLITS, Label, load_labels
from app.ingestion.download import COMMIT, FINQA_FILES, DownloadError, fetch
from app.ingestion.finqa import Question, load_finqa
from app.normalization.pages import Page, build_page

DATA = Path(__file__).resolve().parent.parent / "data"


def download(raw: Path) -> None:
    print(f"FinQA at commit {COMMIT[:12]}, into {raw}")
    for file in FINQA_FILES:
        downloaded = fetch(file, raw)
        megabytes = (raw / file.name).stat().st_size / 1_000_000
        state = "downloaded and checked" if downloaded else "already correct"
        print(f"  {file.name:<20}{megabytes:>6.1f} MB  {state}", flush=True)


def build(raw: Path, processed: Path) -> None:
    print(f"Processed files, into {processed}")
    finqa = load_finqa(raw)
    _write(processed / "pages.jsonl", map(build_page, finqa.pages.values()))
    _write(processed / "questions.jsonl", finqa.questions.values())
    for split in LABELLED_SPLITS:
        _write(processed / "labels" / f"{split}.jsonl", load_labels(raw, split).values())


def _write(path: Path, records: Iterable[Page | Question | Label]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"{path.name}.part")
    count = 0
    # The same line endings everywhere, so the files are identical on Windows and Linux.
    with part.open("w", encoding="utf-8", newline="\n") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False, default=_plain) + "\n")
            count += 1
    part.replace(path)  # the real name appears only when the file is complete
    print(f"  {path.name:<20}{count:>6} records", flush=True)


def _plain(value: object) -> dict[str, object] | str:
    """Tell json how to write our own types."""
    if is_dataclass(value):
        return vars(value)
    if isinstance(value, Decimal):
        return format(value, "f")  # as text, because a JSON number would become a float
    raise TypeError(f"cannot write {type(value).__name__}")


def main() -> int:
    try:
        download(DATA / "raw")
    except DownloadError as error:
        print(error, file=sys.stderr)
        return 1
    build(DATA / "raw", DATA / "processed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
