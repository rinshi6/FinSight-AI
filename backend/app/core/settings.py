"""Settings, read once at startup from the environment or the project's .env file."""

from pathlib import Path

from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class SettingsError(Exception):
    """Startup must stop. The message names each bad setting and never shows its value."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_ignore_empty=True,  # "DB_PASSWORD=" counts as missing
        hide_input_in_errors=True,
    )

    db_host: str = "127.0.0.1"  # not "localhost", which tries IPv6 first and doubles timeouts
    db_port: int = Field(default=5434, ge=1, le=65535)
    db_name: str = "finsight"
    db_user: str = "finsight"
    db_password: SecretStr
    openai_api_key: SecretStr | None = None
    log_level: str = "INFO"


def load_settings(env_file: Path | None = ENV_FILE) -> Settings:
    try:
        return Settings(_env_file=env_file)
    except ValidationError as error:
        problems = [
            f"  {'.'.join(map(str, problem['loc'])).upper()}: {problem['msg']}"
            for problem in error.errors(include_input=False)
        ]
    # Raised outside the except block, so the original error is not attached to this one.
    raise SettingsError(
        "Invalid settings:\n" + "\n".join(problems) + "\nSee .env.example for every setting."
    )
