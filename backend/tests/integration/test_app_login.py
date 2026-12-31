"""The API connects with its own login, which has no special rights (start of AC-2)."""

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from app.core.database import APP_LOGIN, create_db_engine
from app.core.settings import OwnerSettings, load_settings
from database import create_app_login
from pydantic import SecretStr
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import OperationalError

pytestmark = pytest.mark.integration


def test_api_uses_its_own_login_without_special_rights(app_login: None) -> None:
    query = text(
        "SELECT current_user, rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls "
        "FROM pg_roles WHERE rolname = current_user"
    )
    with create_db_engine(load_settings()).connect() as connection:
        user, *rights = connection.execute(query).one()

    assert user == APP_LOGIN
    assert not any(rights)


def test_wrong_password_is_refused(app_login: None) -> None:
    wrong = load_settings().model_copy(update={"db_app_password": SecretStr("wrong")})

    with pytest.raises(OperationalError, match="password authentication failed"):
        create_db_engine(wrong).connect()


def test_programs_can_create_the_login_at_the_same_time(
    engine: Engine, owner_settings: OwnerSettings
) -> None:
    """check.py runs two groups of tests side by side, and both need the login."""
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(create_app_login, [owner_settings] * 6))

    create_db_engine(load_settings()).connect().close()


def test_password_is_hashed_before_it_is_sent(
    engine: Engine, owner_settings: OwnerSettings
) -> None:
    """PostgreSQL can write failed statements to its log, passwords included."""
    sent: list[str] = []

    def record(_connection: Any, _cursor: Any, statement: str, parameters: Any, *_: Any) -> None:
        sent.append(f"{statement} {parameters}")

    event.listen(Engine, "before_cursor_execute", record)
    try:
        create_app_login(owner_settings)
    finally:
        event.remove(Engine, "before_cursor_execute", record)

    assert any("SCRAM-SHA-256$" in statement for statement in sent)
    password = owner_settings.db_app_password.get_secret_value()
    leaked = any(password in statement for statement in sent)
    assert not leaked  # a plain bool, so that a failure does not print the password
