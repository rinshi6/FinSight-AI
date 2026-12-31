"""Prepare the dataset with one command: uv run python scripts/dataset.py

Downloads FinQA into data/raw/ (109 MB) and checks every file. Correct files are kept.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.ingestion.download import COMMIT, FINQA_FILES, DownloadError, fetch

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"


def main() -> int:
    print(f"FinQA at commit {COMMIT[:12]}, into {RAW}")
    for file in FINQA_FILES:
        try:
            downloaded = fetch(file, RAW)
        except DownloadError as error:
            print(error, file=sys.stderr)
            return 1
        megabytes = (RAW / file.name).stat().st_size / 1_000_000
        state = "downloaded and checked" if downloaded else "already correct"
        print(f"  {file.name:<18}{megabytes:>6.1f} MB  {state}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
