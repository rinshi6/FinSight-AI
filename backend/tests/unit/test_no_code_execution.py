"""No text is ever run as code (AC-4, constitution rule 5)."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
FORBIDDEN = {"eval", "exec", "compile", "__import__", "sympify", "parse_expr"}
FILES = sorted([*(ROOT / "backend" / "app").rglob("*.py"), *(ROOT / "scripts").glob("*.py")])


def forbidden_names(code: str) -> list[str]:
    """Any mention counts, so that "run = eval" is found as well as "eval(x)"."""
    found = []
    for node in ast.walk(ast.parse(code)):
        match node:
            case ast.Name(id=name):
                found.append(name)
            case ast.Attribute(value=ast.Name(id="re" | "tokenizer" | "graph"), attr="compile"):
                pass  # prepares a text pattern, a tokenizer or the workflow, not code
            case ast.Attribute(attr=name):
                found.append(name)
            case ast.alias(name=name):
                found.append(name.rpartition(".")[2])
    return sorted(FORBIDDEN.intersection(found))


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.relative_to(ROOT).as_posix())
def test_file_runs_no_text_as_code(path: Path) -> None:
    assert forbidden_names(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("name", sorted(FORBIDDEN))
def test_the_scan_finds_each_name(name: str) -> None:
    for code in (f"{name}(x)", f"run = {name}", f"module.{name}(x)", f"from module import {name}"):
        assert forbidden_names(code) == [name]


def test_the_scan_looks_at_the_real_files() -> None:
    assert len(FILES) > 25
    assert forbidden_names("import re\nre.compile('a')") == []
