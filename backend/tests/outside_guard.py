"""Fails a test that tries to leave this machine, even if the code hides the error.

pytest-socket already blocks the connection. But our gateway turns connection errors into an
ordinary result, so the test could still pass without anyone noticing the attempt.
"""

import socket
from collections.abc import Iterator
from typing import Any

import pytest

LOCAL = {None, "", "localhost", "127.0.0.1", "::1"}


@pytest.fixture(autouse=True)
def outside_lookups(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Every outside address that was looked up. A test that expects one clears the list."""
    found: list[str] = []
    real = socket.getaddrinfo

    def look_up(host: Any, *args: Any, **kwargs: Any) -> Any:
        name = host.decode() if isinstance(host, bytes) else host
        if name in LOCAL:
            return real(host, *args, **kwargs)
        found.append(str(name))
        raise socket.gaierror(f"tests must not look up {name}")

    monkeypatch.setattr(socket, "getaddrinfo", look_up)
    yield found
    if found:
        pytest.fail(f"This test tried to reach {', '.join(sorted(set(found)))}", pytrace=False)
