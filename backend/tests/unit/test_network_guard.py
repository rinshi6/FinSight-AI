"""Tests must never reach the internet, so they can never spend money (AC-8)."""

import re
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx2
import pytest
from pytest_socket import SocketConnectBlockedError

# Reserved for documentation (RFC 5737), so no real server is contacted even if the guard fails.
UNREACHABLE_IP = "192.0.2.10"

TESTS = Path(__file__).resolve().parents[1]
APP = TESTS.parent / "app"


@pytest.mark.filterwarnings("ignore:A test tried to use socket")
def test_openai_api_is_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_dns(host: str, port: int, *args: Any, **kwargs: Any) -> list[Any]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (UNREACHABLE_IP, port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_dns)

    with pytest.raises(SocketConnectBlockedError):
        httpx2.get("https://api.openai.com/v1/models", timeout=1)


def test_a_hidden_attempt_fails_the_test(tmp_path: Path) -> None:
    """Runs pytest on a test that calls OpenAI and swallows the error."""
    (tmp_path / "conftest.py").write_text(
        f"import sys\nsys.path.insert(0, {str(TESTS)!r})\n"
        "from outside_guard import outside_lookups as outside_lookups\n"
    )
    (tmp_path / "test_hidden.py").write_text(
        "from openai import OpenAI, OpenAIError\n"
        "def test_looks_harmless():\n"
        "    try:\n"
        "        OpenAI(api_key='sk-fake', max_retries=0).models.list()\n"
        "    except OpenAIError:\n"
        "        pass\n"
    )
    result = subprocess.run(  # noqa: S603 - a fixed command
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(tmp_path)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    assert result.returncode == 1, result.stdout + result.stderr
    assert "This test tried to reach api.openai.com" in result.stdout


def test_only_the_gateway_imports_openai() -> None:
    users = {
        path.relative_to(APP).as_posix()
        for path in APP.rglob("*.py")
        if re.search(r"^\s*(?:import|from) openai\b", path.read_text(encoding="utf-8"), re.M)
    }

    assert users == {"llm/gateway.py"}
