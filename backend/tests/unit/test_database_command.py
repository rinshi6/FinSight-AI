"""Rolling back deletes everything that was loaded, so it must be asked for twice."""

import sys

import database
import pytest


def test_rollback_needs_an_explicit_flag(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail() -> None:
        raise AssertionError("the command went on without the flag")

    monkeypatch.setattr(database, "load_owner_settings", fail)
    monkeypatch.setattr(sys, "argv", ["database.py", "rollback"])

    with pytest.raises(SystemExit) as stop:
        database.main()

    assert stop.value.code == 2
    assert "--delete-all-data" in capsys.readouterr().err
