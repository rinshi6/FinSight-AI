"""Settings stop the program early, name the problem and never print a value (AC-6, AC-7)."""

import traceback
from pathlib import Path

import pytest
from app.core.settings import Settings, SettingsError, load_settings
from dotenv import dotenv_values

ENV_EXAMPLE = Path(__file__).resolve().parents[3] / ".env.example"
FAKE_SECRET = "fake-secret-for-tests"  # noqa: S105 - not a real secret


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the developer's real settings out of the tests."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


def test_defaults_need_only_a_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_PASSWORD", FAKE_SECRET)

    settings = load_settings(env_file=None)

    assert (settings.db_host, settings.db_port) == ("127.0.0.1", 5434)
    assert settings.db_password.get_secret_value() == FAKE_SECRET
    assert settings.openai_api_key is None


def test_missing_password_is_named() -> None:
    with pytest.raises(SettingsError, match="DB_PASSWORD"):
        load_settings(env_file=None)


def test_blank_password_counts_as_missing(tmp_path: Path) -> None:
    """Copying .env.example without filling it in must not start the program."""
    env_file = tmp_path / ".env"
    env_file.write_text(ENV_EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")

    with pytest.raises(SettingsError, match="DB_PASSWORD"):
        load_settings(env_file=env_file)


def test_every_problem_is_reported_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_PORT", "not-a-port")

    with pytest.raises(SettingsError) as error:
        load_settings(env_file=None)

    assert "DB_PORT" in str(error.value)
    assert "DB_PASSWORD" in str(error.value)


@pytest.mark.parametrize("port", ["0", "70000"])
def test_impossible_port_is_rejected(monkeypatch: pytest.MonkeyPatch, port: str) -> None:
    monkeypatch.setenv("DB_PASSWORD", FAKE_SECRET)
    monkeypatch.setenv("DB_PORT", port)

    with pytest.raises(SettingsError, match="DB_PORT"):
        load_settings(env_file=None)


def test_misspelled_name_in_env_file_is_reported(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(f"DB_PASSWORD=x\nDB_PROT={FAKE_SECRET}\n", encoding="utf-8")

    with pytest.raises(SettingsError, match="DB_PROT") as error:
        load_settings(env_file=env_file)

    assert FAKE_SECRET not in str(error.value)


def test_error_never_shows_a_misplaced_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """A password pasted into the wrong setting must not reach the screen or a log."""
    monkeypatch.setenv("DB_PORT", FAKE_SECRET)

    with pytest.raises(SettingsError) as error:
        load_settings(env_file=None)

    assert FAKE_SECRET not in "".join(traceback.format_exception(error.value))


def test_printed_settings_hide_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_PASSWORD", FAKE_SECRET)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_SECRET)

    settings = load_settings(env_file=None)

    for text in (str(settings), repr(settings), settings.model_dump_json()):
        assert FAKE_SECRET not in text


def test_env_example_matches_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    documented = {name: value for name, value in dotenv_values(ENV_EXAMPLE).items() if value}
    names = set(dotenv_values(ENV_EXAMPLE))
    assert names == {name.upper() for name in Settings.model_fields}

    monkeypatch.setenv("DB_PASSWORD", FAKE_SECRET)
    defaults = load_settings(env_file=None)
    for name, value in documented.items():
        assert str(getattr(defaults, name.lower())) == value, name
