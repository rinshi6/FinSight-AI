"""Prepare the dataset with one command: uv run python scripts/dataset.py

1. Downloads FinQA into data/raw/ (109 MB) and checks every file. Correct files are kept.
2. Writes data/processed/: pages and questions, which the model may see, and labels, which
   it may not. Each file has one JSON record per line.
3. Writes docs/operand-exceptions.md, which checks our numbers against the gold programs of
   train and dev, docs/engine-report.md, which checks our calculator against them, and
   docs/verification-report.md, which damages them and counts the errors that we notice.
4. Picks the 100 dev questions for tuning, if evaluation/dev_sample_100.json does not exist.

With --final-test-totals it also counts the operands of the test split, once ever.
"""

import argparse
import json
import sys
from collections.abc import Iterable
from dataclasses import is_dataclass
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.evaluation import engine_report, seeded_errors
from app.evaluation.labels import LABELLED_SPLITS, Label, load_labels
from app.evaluation.operand_report import Operand, compare, to_markdown, totals
from app.evaluation.tuning_sample import pick_sample
from app.ingestion.download import COMMIT, FINQA_FILES, DownloadError, fetch
from app.ingestion.finqa import DatasetError, Question, load_finqa
from app.normalization.pages import Page, build_page

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
REPORT = ROOT / "docs" / "operand-exceptions.md"
ENGINE_REPORT = ROOT / "docs" / "engine-report.md"
VERIFICATION_REPORT = ROOT / "docs" / "verification-report.md"
SAMPLE = ROOT / "evaluation" / "dev_sample_100.json"
TEST_TOTALS = ROOT / "evaluation" / "test_operand_totals.json"


def download(raw: Path) -> None:
    print(f"FinQA at commit {COMMIT[:12]}, into {raw}")
    for file in FINQA_FILES:
        downloaded = fetch(file, raw)
        megabytes = (raw / file.name).stat().st_size / 1_000_000
        state = "downloaded and checked" if downloaded else "already correct"
        print(f"  {file.name:<20}{megabytes:>6.1f} MB  {state}", flush=True)


def build(raw: Path, processed: Path) -> dict[str, Page]:
    """Write the processed files and return the page of each question."""
    print(f"Processed files, into {processed}")
    finqa = load_finqa(raw)
    pages = {document_id: build_page(page) for document_id, page in finqa.pages.items()}
    write_records(processed / "pages.jsonl", pages.values())
    write_records(processed / "questions.jsonl", finqa.questions.values())
    for split in LABELLED_SPLITS:
        write_records(processed / "labels" / f"{split}.jsonl", load_labels(raw, split).values())
    return {key: pages[question.document_id] for key, question in finqa.questions.items()}


def report(raw: Path, pages: dict[str, Page], path: Path, test_totals: Path) -> None:
    # Never the test labels, so they cannot shape the parser. Only stored totals are shown.
    results = {split: _operands(raw, pages, split) for split in ("train", "dev")}
    test = json.loads(test_totals.read_text(encoding="utf-8")) if test_totals.exists() else None
    path.write_text(to_markdown(results, test), encoding="utf-8", newline="\n")
    print(f"Operand report, in {path}")


def report_engine(raw: Path, pages: dict[str, Page], path: Path) -> None:
    results = {
        split: [
            engine_report.compare(label, pages[label.key])
            for label in load_labels(raw, split).values()
        ]
        for split in ("train", "dev")
    }
    path.write_text(engine_report.to_markdown(results), encoding="utf-8", newline="\n")
    print(f"Engine report, in {path}")


def report_checks(raw: Path, processed: Path, pages: dict[str, Page], path: Path) -> None:
    lines = (processed / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    questions = {each["key"]: each["question"] for each in map(json.loads, lines)}
    seeded, alarms = {}, {}
    for split in ("train", "dev"):
        labels = load_labels(raw, split).values()
        seeded[split], alarms[split] = seeded_errors.results(labels, questions, pages)
    path.write_text(seeded_errors.to_markdown(seeded, alarms), encoding="utf-8", newline="\n")
    print(f"Verification report, in {path}")


def count_test_once(raw: Path, pages: dict[str, Page], path: Path) -> None:
    """Store how the test operands match, without saying which ones do not."""
    if path.exists():
        raise DatasetError(f"The test operands were already counted, in {path}")
    text = json.dumps(totals(_operands(raw, pages, "test")), indent=2) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"Test totals, in {path}")


def _operands(raw: Path, pages: dict[str, Page], split: str) -> list[Operand]:
    labels = load_labels(raw, split).values()
    return [operand for label in labels for operand in compare(label, pages[label.key])]


def sample(raw: Path) -> None:
    # Never replaced, because scores on two different samples cannot be compared.
    if not SAMPLE.exists():
        SAMPLE.parent.mkdir(exist_ok=True)
        keys = pick_sample(load_labels(raw, "dev").values(), 100)
        SAMPLE.write_text(json.dumps(keys, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Tuning sample, in {SAMPLE}")


def write_records(path: Path, records: Iterable[Page | Question | Label]) -> None:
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
    parser = argparse.ArgumentParser(description="Download, build and check the dataset.")
    parser.add_argument(
        "--final-test-totals", action="store_true", help="count the test operands, once ever"
    )
    count_test = parser.parse_args().final_test_totals
    raw = DATA / "raw"
    try:
        download(raw)
        pages = build(raw, DATA / "processed")
        if count_test:
            count_test_once(raw, pages, TEST_TOTALS)
    except (DownloadError, DatasetError) as error:
        print(error, file=sys.stderr)
        return 1
    report(raw, pages, REPORT, TEST_TOTALS)
    report_engine(raw, pages, ENGINE_REPORT)
    report_checks(raw, DATA / "processed", pages, VERIFICATION_REPORT)
    sample(raw)
    return 0


if __name__ == "__main__":
    sys.exit(main())
