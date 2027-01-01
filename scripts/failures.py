"""Sort the failures of a stored run by cause: uv run python scripts/failures.py

Writes evaluation/failures/RUN.jsonl with one main cause for each failed question, and prints the
totals. A review is a line in evaluation/failures/RUN.notes.jsonl with the key, the cause and a
note. It overrules the cause that code found. --show 1 10 prints the first ten of the 60 failures
that are picked for reading. It costs nothing.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.evaluation.failures import Cause, cause, to_read
from app.evaluation.labels import load_labels
from app.ingestion.finqa import FinQA, load_finqa
from app.normalization.pages import build_page
from evaluate import RAW, RESULTS, ROOT

RUN = "search.v4-gpt-6-luna-low-883"
FOLDER = ROOT / "evaluation" / "failures"


def read(path: Path) -> list[dict[str, Any]]:
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    return [json.loads(line) for line in lines]


def combine(causes: dict[str, Cause], notes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row for each failure. A note must belong to a failure and name a known cause."""
    reviews = {note["key"]: note for note in notes}
    if unknown := reviews.keys() - causes.keys():
        raise ValueError(f"these notes belong to no failure: {sorted(unknown)}")
    rows = []
    for key, found in causes.items():
        row: dict[str, Any] = {"key": key, "cause": found.value}
        if review := reviews.get(key):
            row["cause"] = Cause(review["cause"]).value
            row |= {"found_by_code": found.value, "note": review["note"]}
        rows.append(row)
    return rows


def show(row: dict[str, Any], finqa: FinQA, label: Any, found: Cause) -> None:
    question = finqa.questions[row["key"]]
    pages = {name: build_page(finqa.pages[name]) for name in {question.document_id, *row["pages"]}}
    lines = {unit.id: unit.text for page in pages.values() for unit in page.evidence}
    print(f"\n## {row['key']} [{found.value}] {question.question}")
    print(f"gold: {label.program} = {label.exe_ans} (answer: {label.answer})")
    for unit in label.gold_inds:
        print(f"   {unit}: {lines.get(f'{question.document_id}#{unit}', '?')[:400]}")
    print(f"ours: {' '.join(row['program'])} = {row['prediction']} {row.get('reason', '')}")
    print(f"   pages: {', '.join(row['pages'])}")
    for unit in dict.fromkeys(source.partition("_c")[0] for source in row["sources"]):
        print(f"   {unit}: {lines.get(unit, '?')[:300]}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Sort the failures of a run by cause.")
    parser.add_argument("--run", default=RUN)
    parser.add_argument("--show", nargs=2, type=int, metavar=("FIRST", "LAST"))
    options = parser.parse_args()
    finqa, labels = load_finqa(RAW), load_labels(RAW, "dev")
    failed = [row for row in read(RESULTS / f"{options.run}.jsonl") if row["category"] != "correct"]
    causes = {
        row["key"]: cause(row, labels[row["key"]], finqa.questions[row["key"]].document_id)
        for row in failed
    }
    if options.show:
        rows = {row["key"]: row for row in failed}
        first, last = options.show
        for key in to_read(causes)[first - 1 : last]:
            show(rows[key], finqa, labels[key], causes[key])
        return 0

    combined = combine(causes, read(FOLDER / f"{options.run}.notes.jsonl"))
    FOLDER.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in combined)
    (FOLDER / f"{options.run}.jsonl").write_text(text, encoding="utf-8", newline="\n")
    by_code = Counter(found.value for found in causes.values())
    final = Counter(row["cause"] for row in combined)
    for name in Cause:
        print(
            f"{name.value:<22}{by_code[name.value]:>5} by code{final[name.value]:>5} after review"
        )
    print(f"{len(combined)} failures, {sum('note' in row for row in combined)} of them read")
    return 0


if __name__ == "__main__":
    sys.exit(main())
