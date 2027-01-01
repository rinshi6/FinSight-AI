"""Settings stop the program early, name the problem and never print a value (AC-6, AC-7)."""

import traceback
from pathlib import Path

import pytest
from app.core.settings import (
    OwnerSettings,
    Settings,
    SettingsError,
    load_owner_settings,
    load_settings,
)
from dotenv import dotenv_values

ENV_EXAMPLE = Path(__file__).resolve().parents[3] / ".env.example"
FAKE_SECRET = "fake-secret-for-tests"  # noqa: S105 - not a real secret
NAMES = {name.upper() for name in Settings.model_fields | OwnerSettings.model_fields}


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the developer's real settings out of the tests."""
    for name in NAMES:
        monkeypatch.delenv(name, raising=False)


def test_defaults_need_only_a_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_APP_PASSWORD", FAKE_SECRET)

    settings = load_settings(env_file=None)

    assert (settings.db_host, settings.db_port) == ("127.0.0.1", 5434)
    assert settings.db_app_password.get_secret_value() == FAKE_SECRET
    assert settings.openai_api_key is None


def test_api_settings_leave_out_the_owners_password(tmp_path: Path) -> None:
    """Both programs read one file, but the API must not hold a password that sees labels."""
    env_file = tmp_path / ".env"
    env_file.write_text(f"DB_PASSWORD={FAKE_SECRET}\nDB_APP_PASSWORD=app\n", encoding="utf-8")

    api = load_settings(env_file)
    owner = load_owner_settings(env_file)

    assert "db_password" not in api.model_dump()
    assert owner.db_password.get_secret_value() == FAKE_SECRET
    assert owner.db_app_password.get_secret_value() == "app"


def test_api_starts_without_the_owners_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_APP_PASSWORD", FAKE_SECRET)

    load_settings(env_file=None)
    with pytest.raises(SettingsError, match="DB_PASSWORD"):
        load_owner_settings(env_file=None)


def test_missing_password_is_named() -> None:
    with pytest.raises(SettingsError, match="DB_APP_PASSWORD"):
        load_settings(env_file=None)


def test_blank_password_counts_as_missing(tmp_path: Path) -> None:
    """Copying .env.example without filling it in must not start the program."""
    env_file = tmp_path / ".env"
    env_file.write_text(ENV_EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")

    with pytest.raises(SettingsError, match="DB_APP_PASSWORD"):
        load_settings(env_file=env_file)


def test_every_problem_is_reported_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_PORT", "not-a-port")

    with pytest.raises(SettingsError) as error:
        load_settings(env_file=None)

    assert "DB_PORT" in str(error.value)
    assert "DB_APP_PASSWORD" in str(error.value)


@pytest.mark.parametrize("port", ["0", "70000"])
def test_impossible_port_is_rejected(monkeypatch: pytest.MonkeyPatch, port: str) -> None:
    monkeypatch.setenv("DB_APP_PASSWORD", FAKE_SECRET)
    monkeypatch.setenv("DB_PORT", port)

    with pytest.raises(SettingsError, match="DB_PORT"):
        load_settings(env_file=None)


def test_log_level_may_be_written_in_lower_case(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_APP_PASSWORD", FAKE_SECRET)
    monkeypatch.setenv("LOG_LEVEL", "debug")
    assert load_settings(env_file=None).log_level == "DEBUG"

    monkeypatch.setenv("LOG_LEVEL", "loud")
    with pytest.raises(SettingsError, match="LOG_LEVEL"):
        load_settings(env_file=None)


def test_misspelled_name_in_env_file_is_reported(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(f"DB_APP_PASSWORD=x\nDB_PROT={FAKE_SECRET}\n", encoding="utf-8")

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
    monkeypatch.setenv("DB_APP_PASSWORD", FAKE_SECRET)
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_SECRET)

    settings = load_settings(env_file=None)

    for text in (str(settings), repr(settings), settings.model_dump_json()):
        assert FAKE_SECRET not in text


def test_env_example_matches_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    documented = {name: value for name, value in dotenv_values(ENV_EXAMPLE).items() if value}
    names = set(dotenv_values(ENV_EXAMPLE))
    assert names == NAMES

    monkeypatch.setenv("DB_APP_PASSWORD", FAKE_SECRET)
    monkeypatch.setenv("DB_PASSWORD", FAKE_SECRET)
    defaults = (
        load_owner_settings(env_file=None).model_dump() | load_settings(env_file=None).model_dump()
    )
    for name, value in documented.items():
        assert str(defaults[name.lower()]) == value, name
