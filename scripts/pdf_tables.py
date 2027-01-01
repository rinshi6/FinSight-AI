"""Measure the table reader on real reports: uv run python scripts/pdf_tables.py

Downloads the reports into data/pdf, reads the pages with a table that was checked by hand, and
compares each cell. The result goes to evaluation/pdf_tables/results.json. It costs nothing.
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.evaluation.pdf_report import Report, compare, load_expected, tables_on
from app.ingestion.download import DownloadError, SourceFile, fetch
from evaluate import ROOT, git

EXPECTED = ROOT / "evaluation" / "pdf_tables"
PDFS = ROOT / "data" / "pdf"


def download(report: Report) -> Path:
    base_url, name = report.url.rsplit("/", 1)
    fetch(SourceFile(name, report.sha256), PDFS, base_url)
    return PDFS / name


def measure() -> list[dict[str, Any]]:
    reports, tables = load_expected(EXPECTED)
    used = [reports[name] for name in sorted({table.report for table in tables})]
    with ThreadPoolExecutor(4) as pool:
        files = dict(zip((r.name for r in used), pool.map(download, used), strict=True))
    return [
        {
            "group": table.group,
            "report": table.report,
            "company": reports[table.report].company,
            "page": table.page,
            **asdict(compare(table.table, tables_on(files[table.report], table.page))),
        }
        for table in sorted(tables, key=lambda t: (t.group, t.report, t.page))
    ]


def main() -> int:
    try:
        rows = measure()
    except DownloadError as error:
        print(error, file=sys.stderr)
        return 1
    for row in rows:
        print(f"{row['group']:13} {row['report']:8} page {row['page']:3}", end="  ")
        print(f"{row['right']:3} of {row['cells']:3} right, {row['extra']} extra")
    for group in sorted({row["group"] for row in rows}):
        part = [row for row in rows if row["group"] == group]
        right, cells = (sum(row[key] for row in part) for key in ("right", "cells"))
        print(f"{group}: {right} of {cells} cells right ({right / cells:.1%}), {len(part)} tables")
    # Uncommitted rules could not be found again later.
    changed = git(
        "status", "--porcelain", "--", "backend/app/ingestion", "evaluation/pdf_tables/*-*"
    )
    if changed:
        print("Not stored: commit the table reader and the expected tables first.")
        return 0
    result = {"git_commit": git("rev-parse", "HEAD"), "tables": rows}
    (EXPECTED / "results.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
