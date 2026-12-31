"""The processed files are repeatable and hold nothing that inference may not see (AC-3, AC-11)."""

import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.dataset

ROOT = Path(__file__).resolve().parents[3]
FILES = {"pages.jsonl", "questions.jsonl"} | {
    f"labels/{split}.jsonl" for split in ("train", "dev", "test")
}


def checksums(folder: Path) -> dict[str, str]:
    return {
        path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in folder.rglob("*")
        if path.is_file()
    }


@pytest.fixture(scope="module")
def builds(raw_folder: Path, tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """Two builds with different seeds, because the seed changes the order of a Python set."""
    code = "import sys; from pathlib import Path; from dataset import build; "
    code += "build(Path(sys.argv[1]), Path(sys.argv[2]))"
    folders = tmp_path_factory.mktemp("first"), tmp_path_factory.mktemp("second")
    running = [
        subprocess.Popen(  # noqa: S603 - a fixed command, never user input
            [sys.executable, "-c", code, str(raw_folder), str(folder)],
            cwd=ROOT / "scripts",
            env={**os.environ, "PYTHONHASHSEED": str(seed)},
        )
        for seed, folder in enumerate(folders)
    ]
    assert [process.wait(timeout=300) for process in running] == [0, 0]
    return folders


def lines(path: Path) -> Iterator[Any]:
    with path.open(encoding="utf-8") as file:
        yield from map(json.loads, file)


def keys(value: Any) -> set[str]:
    """Every field name, at any depth."""
    if isinstance(value, dict):
        return set(value).union(*map(keys, value.values()))
    if isinstance(value, list):
        return set().union(*map(keys, value))
    return set()


def test_two_builds_are_identical(builds: tuple[Path, Path]) -> None:
    first, second = map(checksums, builds)

    assert first.keys() == FILES
    assert first == second


def test_no_other_field_reaches_pages_or_questions(
    builds: tuple[Path, Path], raw_folder: Path
) -> None:
    source = json.loads((raw_folder / "dev.json").read_text(encoding="utf-8"))
    everything = {name for record in source for name in (*record, *record["qa"])}
    forbidden = everything - {
        *("id", "filename", "pre_text", "post_text", "table", "table_ori"),
        *("qa", "question"),
    }
    assert {"program", "exe_ans", "gold_inds", "model_input", "table_retrieved"} <= forbidden

    for name in ("pages.jsonl", "questions.jsonl"):
        found = set().union(*map(keys, lines(builds[0] / name)))
        assert not found & (forbidden | {"qa"}), name


def test_every_record_is_written(builds: tuple[Path, Path]) -> None:
    counts = {name: sum(1 for _ in lines(builds[0] / name)) for name in FILES}

    assert counts == {
        "pages.jsonl": 2789,
        "questions.jsonl": 9200,
        "labels/train.jsonl": 6251,
        "labels/dev.jsonl": 883,
        "labels/test.jsonl": 1147,
    }


def test_values_are_exact_text(builds: tuple[Path, Path]) -> None:
    """JSON numbers become floats when they are read, so decimals are stored as text."""
    page = next(lines(builds[0] / "pages.jsonl"))
    numbers = [number for unit in page["evidence"] for number in unit["numbers"]]

    assert numbers
    assert all(isinstance(number["value"], str) for number in numbers)
