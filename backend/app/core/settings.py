"""Settings, read once at startup from the environment or the project's .env file.

The API and the setup commands read the same file but not the same settings. The API never
holds the owner's password, because that login can read the labels.
"""

from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

from dotenv import dotenv_values
from pydantic import BeforeValidator, Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class SettingsError(Exception):
    """Startup must stop. The message names each bad setting and never shows its value."""


class DatabaseSettings(BaseSettings):
    """Where the database is, and the password of the API's own login."""

    model_config = SettingsConfigDict(
        env_ignore_empty=True,  # "DB_PASSWORD=" counts as missing
        hide_input_in_errors=True,
        extra="ignore",  # each class skips the other's settings; _load reports unknown names
    )

    db_host: str = "127.0.0.1"  # not "localhost", which tries IPv6 first and doubles timeouts
    db_port: int = Field(default=5434, ge=1, le=65535)
    db_name: str = "finsight"
    db_app_password: SecretStr


class Settings(DatabaseSettings):
    """What the API needs."""

    openai_api_key: SecretStr | None = None
    llm_model: str = "gpt-6-luna"
    llm_effort: Literal["none", "low", "medium", "high", "xhigh", "max"] = "low"
    llm_service_tier: Literal["default", "flex"] = "default"
    llm_max_output_tokens: int = Field(default=4000, ge=16, le=128_000)  # reasoning included
    llm_timeout_seconds: int = Field(default=60, ge=1, le=900)
    embedding_model: str = "text-embedding-3-small"  # another model needs its own index
    question_budget_usd: Decimal = Field(default=Decimal("0.01"), ge=0, le=1)
    log_level: Annotated[
        Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"], BeforeValidator(str.upper)
    ] = "INFO"


class OwnerSettings(DatabaseSettings):
    """What the commands need that create and fill the database."""

    db_user: str = "finsight"
    db_password: SecretStr


def load_settings(env_file: Path | None = ENV_FILE) -> Settings:
    return _load(Settings, env_file)


def load_owner_settings(env_file: Path | None = ENV_FILE) -> OwnerSettings:
    return _load(OwnerSettings, env_file)


def _load[T: DatabaseSettings](kind: type[T], env_file: Path | None) -> T:
    known = {name.upper() for name in Settings.model_fields | OwnerSettings.model_fields}
    in_file = dotenv_values(env_file) if env_file else {}
    problems = [f"  {name}: Unknown setting" for name in in_file if name.upper() not in known]
    try:
        settings = kind(_env_file=env_file)
        if not problems:
            return settings
    except ValidationError as error:
        problems += [
            f"  {'.'.join(map(str, problem['loc'])).upper()}: {problem['msg']}"
            for problem in error.errors(include_input=False)
        ]
    # Raised outside the except block, so the original error is not attached to this one.
    raise SettingsError(
        "Invalid settings:\n" + "\n".join(problems) + "\nSee .env.example for every setting."
    )
