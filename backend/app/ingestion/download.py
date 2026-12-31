"""Downloads FinQA at one commit and proves that every byte is the one we measured."""

import hashlib
from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path
from urllib.request import urlopen

COMMIT = "0f16e2867befa6840783e58be38c9efb9229d742"
BASE_URL = f"https://raw.githubusercontent.com/czyssrs/FinQA/{COMMIT}"
TIMEOUT_SECONDS = 30.0  # for each wait on the server, not for the whole file
CHUNK_BYTES = 1024 * 1024


class DownloadError(Exception):
    """The message names the file and says what went wrong."""


@dataclass(frozen=True)
class SourceFile:
    path: str  # inside the FinQA repository
    sha256: str

    @property
    def name(self) -> str:
        return self.path.rsplit("/", 1)[-1]


FINQA_FILES = (
    SourceFile(
        "dataset/train.json",
        "49f237eb9779b569473b26b08048867d04635a7cc39ad6a7a5664c55bb428db6",
    ),
    SourceFile(
        "dataset/dev.json",
        "a847fb7e0d61a3125a1e2909852df6b89f1ee64d2c5ff1bf689e332214deee51",
    ),
    SourceFile(
        "dataset/test.json",
        "831dbfb2e785dbc227f895ce3f24046433467aec67b09db2bd6ac7692a8a30dc",
    ),
    SourceFile(
        "dataset/private_test.json",
        "94dfd3f82aeeb91835da7a161c5d64b9223ed3c630a27457cf5695da2ee24756",
    ),
    SourceFile(
        "code/evaluate/evaluate.py",
        "845cd131cab843eceff256cf6d392978cc470a7da4a80107beb56027fdca5c13",
    ),
    SourceFile(
        "code/evaluate/example_predictions.json",
        "cdd96086e5086cd5544f4e92885fc71635fe812b628a455fdc882adaaa9b4e9e",
    ),
    SourceFile(
        "LICENSE",
        "92c0e67bd762c15c07ba60de09558338315a8ebf99aac4f51f487179809ac087",
    ),
)


def fetch(file: SourceFile, folder: Path, base_url: str = BASE_URL) -> bool:
    """Make sure the correct file is in the folder. Returns False if it already was."""
    target = folder / file.name
    if target.exists():
        with target.open("rb") as existing:
            if hashlib.file_digest(existing, "sha256").hexdigest() == file.sha256:
                return False
        # Removed before the download, so a failure cannot leave the damaged file in use.
        target.unlink()

    folder.mkdir(parents=True, exist_ok=True)
    part = folder / f"{file.name}.part"
    try:
        actual = _save(f"{base_url}/{file.path}", part)
        if actual != file.sha256:
            raise DownloadError(
                f"{file.name}: wrong SHA-256, so this is not the file we measured. "
                f"Expected {file.sha256}, got {actual}."
            )
        # The real name appears only now, so a file that has it is always complete.
        part.replace(target)
    except (OSError, HTTPException) as error:
        raise DownloadError(f"{file.name}: download failed ({error}). Try again.") from error
    finally:
        part.unlink(missing_ok=True)
    return True


def _save(url: str, part: Path) -> str:
    """Write the body to disk piece by piece and return its SHA-256."""
    digest = hashlib.sha256()
    received = 0
    # The address is a constant in this file, or a local server in the tests.
    with urlopen(url, timeout=TIMEOUT_SECONDS) as response, part.open("wb") as output:  # noqa: S310
        while chunk := response.read(CHUNK_BYTES):
            output.write(chunk)
            digest.update(chunk)
            received += len(chunk)
        declared = response.headers["Content-Length"]
    # Python does not report a connection that closes early, so compare the sizes.
    if declared is not None and received != int(declared):
        raise ConnectionError(f"got {received} of {declared} bytes")
    return digest.hexdigest()
