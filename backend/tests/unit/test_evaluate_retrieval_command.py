"""The command that measures search names the code that it started with."""

from types import SimpleNamespace
from typing import Any

import evaluate_retrieval
import pytest
from app.ingestion.finqa import DatasetError


def test_the_commit_is_read_before_the_long_measurement(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def git(*arguments: str) -> str:
        asked.append(arguments[0])
        return ""

    def stop(_: Any) -> None:
        raise DatasetError("the measurement would start here")

    settings = SimpleNamespace(openai_api_key="set")
    monkeypatch.setattr(evaluate_retrieval, "load_settings", lambda: settings)
    monkeypatch.setattr(evaluate_retrieval, "git", git)
    monkeypatch.setattr(evaluate_retrieval, "load_finqa", stop)

    assert evaluate_retrieval.main() == 1
    assert asked == ["status", "rev-parse"]
