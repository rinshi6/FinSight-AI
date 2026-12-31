"""Tests must never reach the internet, so they can never spend money (AC-8)."""

import socket
from typing import Any

import httpx2
import pytest
from pytest_socket import SocketConnectBlockedError

# Reserved for documentation (RFC 5737), so no real server is contacted even if the guard fails.
UNREACHABLE_IP = "192.0.2.10"


@pytest.mark.filterwarnings("ignore:A test tried to use socket")
def test_openai_api_is_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_dns(host: str, port: int, *args: Any, **kwargs: Any) -> list[Any]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (UNREACHABLE_IP, port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_dns)

    with pytest.raises(SocketConnectBlockedError):
        httpx2.get("https://api.openai.com/v1/models", timeout=1)
