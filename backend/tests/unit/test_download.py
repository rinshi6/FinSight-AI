"""A file gets its real name only when every byte is right (AC-1)."""

import hashlib
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from app.ingestion import download
from app.ingestion.download import DownloadError, SourceFile, fetch

GOOD = b'[{"id": "invented"}]' * 1000
FILE = SourceFile("dataset/dev.json", hashlib.sha256(GOOD).hexdigest())


class FakeGitHub(ThreadingHTTPServer):
    """Serves one body. Each test spoils it in a different way."""

    status = 200
    body = GOOD
    declared_length = len(GOOD)
    stalls = False

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.requested: list[str] = []
        self.finished = threading.Event()
        self.url = f"http://127.0.0.1:{self.server_port}"


class Handler(BaseHTTPRequestHandler):
    server: FakeGitHub

    def do_GET(self) -> None:
        self.server.requested.append(self.path)
        self.send_response(self.server.status)
        self.send_header("Content-Length", str(self.server.declared_length))
        self.end_headers()
        self.wfile.write(self.server.body)
        if self.server.stalls:
            self.wfile.flush()
            self.server.finished.wait(10)

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def github() -> Iterator[FakeGitHub]:
    with FakeGitHub() as server:
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        yield server
        server.finished.set()
        server.shutdown()


def test_correct_file_is_saved(github: FakeGitHub, tmp_path: Path) -> None:
    folder = tmp_path / "data" / "raw"  # does not exist yet, as in a fresh clone

    assert fetch(FILE, folder, github.url) is True

    assert (folder / "dev.json").read_bytes() == GOOD
    assert [path.name for path in folder.iterdir()] == ["dev.json"]
    assert github.requested == ["/dataset/dev.json"]


def test_correct_file_is_not_downloaded_again(github: FakeGitHub, tmp_path: Path) -> None:
    (tmp_path / "dev.json").write_bytes(GOOD)

    assert fetch(FILE, tmp_path, github.url) is False

    assert github.requested == []


def test_one_changed_byte_fails_and_leaves_nothing(github: FakeGitHub, tmp_path: Path) -> None:
    github.body = b"{" + GOOD[1:]

    with pytest.raises(DownloadError, match=r"dev\.json.*SHA-256"):
        fetch(FILE, tmp_path, github.url)

    assert list(tmp_path.iterdir()) == []


def test_missing_file_fails_and_leaves_nothing(github: FakeGitHub, tmp_path: Path) -> None:
    github.status = 404

    with pytest.raises(DownloadError, match=r"dev\.json.*404"):
        fetch(FILE, tmp_path, github.url)

    assert list(tmp_path.iterdir()) == []


def test_cut_connection_fails_and_leaves_nothing(github: FakeGitHub, tmp_path: Path) -> None:
    github.body = GOOD[:5000]

    with pytest.raises(DownloadError, match=r"dev\.json.*5000 of 20000 bytes"):
        fetch(FILE, tmp_path, github.url)

    assert list(tmp_path.iterdir()) == []


def test_silent_server_fails_and_leaves_nothing(
    github: FakeGitHub, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(download, "TIMEOUT_SECONDS", 0.2)
    github.body = GOOD[:5000]
    github.stalls = True

    with pytest.raises(DownloadError, match=r"dev\.json.*timed out"):
        fetch(FILE, tmp_path, github.url)

    assert list(tmp_path.iterdir()) == []


def test_damaged_local_file_is_replaced(github: FakeGitHub, tmp_path: Path) -> None:
    (tmp_path / "dev.json").write_bytes(b"damaged")
    (tmp_path / "dev.json.part").write_bytes(b"left by a crash")

    assert fetch(FILE, tmp_path, github.url) is True

    assert (tmp_path / "dev.json").read_bytes() == GOOD
    assert [path.name for path in tmp_path.iterdir()] == ["dev.json"]


def test_damaged_local_file_is_gone_even_if_the_download_fails(
    github: FakeGitHub, tmp_path: Path
) -> None:
    (tmp_path / "dev.json").write_bytes(b"damaged")
    github.status = 404

    with pytest.raises(DownloadError):
        fetch(FILE, tmp_path, github.url)

    assert list(tmp_path.iterdir()) == []


def test_finqa_is_pinned_to_one_commit() -> None:
    assert download.COMMIT in download.BASE_URL
    assert [file.name for file in download.FINQA_FILES] == [
        "train.json",
        "dev.json",
        "test.json",
        "private_test.json",
        "evaluate.py",
        "example_predictions.json",
        "LICENSE",
    ]
