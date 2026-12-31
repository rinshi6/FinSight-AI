"""Download the reranking model (91 MB): uv run python scripts/download_reranker.py

It runs on your computer and costs nothing. Every file is compared with its known checksum.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.ingestion.download import DownloadError, fetch
from app.retrieval.rerank import BASE_URL, FILES, FOLDER, NAME


def main() -> int:
    print(f"Model: {NAME}")
    for file in FILES:
        try:
            new = fetch(file, FOLDER, BASE_URL)
        except DownloadError as error:
            print(error, file=sys.stderr)
            return 1
        print(f"{file.name}: {'downloaded' if new else 'already there'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
