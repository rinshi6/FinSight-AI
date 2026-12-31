"""Loading happens completely or not at all, and never includes test labels (AC-5, AC-7)."""

import sys
from pathlib import Path

import database as command
import pytest
from app.evaluation.labels import Label
from app.evaluation.store import save_questions
from app.ingestion.finqa import DatasetError, Question, RawPage
from app.normalization.pages import build_page
from database import load
from dataset import write_records
from sqlalchemy import Engine, text

pytestmark = pytest.mark.integration

ID = "EXMP/2023/page_10.pdf"
TABLES = ("document", "evidence_unit", "table_cell", "eval.question", "eval.label")


def write_files(folder: Path, sentence: str = "revenue was $ 650 .") -> Path:
    """One invented page with a question in each split, as scripts/dataset.py writes them."""
    table = (("", "2023"), ("revenue", "$ 650"))
    page = build_page(RawPage(ID, (sentence,), (), table, table))
    splits = ("train", "dev", "test")
    questions = [Question(f"{split}:{ID}-1", split, ID, "how much ?") for split in splits]
    write_records(folder / "pages.jsonl", [page])
    write_records(folder / "questions.jsonl", questions)
    for question in questions:
        label = Label(question.key, "add(650, 0)", 650.0, {"table_1": "..."}, "650")
        write_records(folder / "labels" / f"{question.split}.jsonl", [label])
    return folder


def snapshot(engine: Engine) -> dict[str, list[str]]:
    with engine.connect() as connection:
        return {
            table: sorted(connection.scalars(text(f"SELECT t::text FROM {table} t")))  # noqa: S608
            for table in TABLES
        }


def test_load_fills_every_table_without_test_labels(database: Engine, tmp_path: Path) -> None:
    load(database, write_files(tmp_path))

    rows = snapshot(database)
    assert {table: len(found) for table, found in rows.items()} == {
        "document": 1,
        "evidence_unit": 3,
        "table_cell": 4,
        "eval.question": 3,
        "eval.label": 2,
    }
    assert not any("test:" in row for row in rows["eval.label"])
    with database.connect() as connection:
        stored = connection.execute(text("SELECT exe_ans, gold_inds FROM eval.label")).first()
    assert stored == (650.0, {"table_1": "..."})


def test_loading_again_gives_the_same_rows(database: Engine, tmp_path: Path) -> None:
    folder = write_files(tmp_path)
    load(database, folder)
    first = snapshot(database)

    load(database, folder)

    assert snapshot(database) == first


@pytest.mark.parametrize("broken", ["labels/dev.jsonl", "questions.jsonl", "pages.jsonl"])
def test_a_broken_last_record_leaves_the_earlier_rows(
    database: Engine, tmp_path: Path, broken: str
) -> None:
    load(database, write_files(tmp_path))
    before = snapshot(database)

    write_files(tmp_path, sentence="this page has changed .")
    with (tmp_path / broken).open("a", encoding="utf-8") as file:
        file.write('{"key": "secret-content"\n')

    with pytest.raises(DatasetError, match=r"line \d") as error:
        load(database, tmp_path)

    assert Path(broken).name in str(error.value)
    assert "secret-content" not in str(error.value)  # it could be an answer
    assert snapshot(database) == before


def test_a_failure_after_the_pages_undoes_them_too(database: Engine, tmp_path: Path) -> None:
    """Labels are checked when the new pages are already in place."""
    load(database, write_files(tmp_path))
    before = snapshot(database)

    write_files(tmp_path, sentence="this page has changed .")
    stray = Label("dev:unknown", "add(1, 1)", 2.0, {}, "2")
    write_records(tmp_path / "labels" / "dev.jsonl", [stray])

    with pytest.raises(DatasetError, match="dev:unknown"):
        load(database, tmp_path)

    assert snapshot(database) == before


def test_test_labels_are_refused(database: Engine) -> None:
    question = Question("test:q", "test", ID, "how much ?")
    label = Label("test:q", "add(1, 1)", 2.0, {}, "2")

    with database.begin() as connection:
        with pytest.raises(DatasetError, match="test:q"):
            save_questions(connection, [question], [label])


def test_missing_files_name_the_command_to_run(database: Engine, tmp_path: Path) -> None:
    with pytest.raises(DatasetError, match=r"scripts/dataset\.py"):
        load(database, tmp_path)


def test_missing_tables_name_the_command_to_run(empty_database: Engine, tmp_path: Path) -> None:
    with pytest.raises(DatasetError, match=r"scripts/database\.py upgrade"):
        load(empty_database, write_files(tmp_path))


def test_the_command_reports_a_problem_without_a_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.setattr(command, "PROCESSED", tmp_path)
    monkeypatch.setattr(sys, "argv", ["database.py", "load"])

    assert command.main() == 1
    assert "scripts/dataset.py" in capsys.readouterr().err
