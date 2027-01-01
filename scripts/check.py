"""Run every code check at once: uv run python scripts/check.py

The checks only read the code, so they run side by side. Tests that measure seconds come
afterwards, because a busy computer would make them fail. Each output is printed in full. The
exit code is 1 if any check fails.

The dataset tests need the files from scripts/dataset.py. CI leaves them out with
--skip-dataset, because it does not download the dataset.
"""

import argparse
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DATASET = {"dataset tests", "database tests on the dataset", "official evaluator"}

# Without the cache, because several pytest processes would write to the same one.
PYTEST = ["pytest", "-q", "-p", "no:cacheprovider", "-m"]

# Calculations and scoring must stay tested (NFR-09). The unit tests alone have to reach it.
COVERAGE = [
    "--cov=app.calculation",
    "--cov=app.verification",
    "--cov=app.evaluation.benchmark",
    "--cov-report=term-missing:skip-covered",
    "--cov-fail-under=90",
]

# Two ruff processes sharing one cache collide on Windows, so both run without it.
CHECKS = {
    "lint": ["ruff", "check", "--no-cache", "."],
    "format": ["ruff", "format", "--check", "--no-cache", "."],
    "types": ["mypy"],
    "unit tests": [*PYTEST, "not dataset and not integration and not timing", *COVERAGE],
    "database tests": [*PYTEST, "integration and not dataset and not timing"],
    "dataset tests": [*PYTEST, "dataset and not integration and not official"],
    "official evaluator": [*PYTEST, "official"],
    "database tests on the dataset": [*PYTEST, "dataset and integration"],
}
ALONE = {"timing tests": [*PYTEST, "timing"]}


def run(command: list[str]) -> tuple[bool, str, float]:
    start = time.perf_counter()
    result = subprocess.run(  # noqa: S603 - fixed commands from CHECKS, never user input
        [sys.executable, "-m", *command],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output = (result.stdout + result.stderr).strip()
    return result.returncode == 0, output, time.perf_counter() - start


def main() -> int:
    parser = argparse.ArgumentParser(description="Run every code check at once.")
    parser.add_argument("--skip-dataset", action="store_true", help="leave out the dataset tests")
    skip_dataset = parser.parse_args().skip_dataset
    checks = {name: c for name, c in CHECKS.items() if not (skip_dataset and name in DATASET)}

    failed = []
    for group in (checks, ALONE):
        with ThreadPoolExecutor() as pool:
            running = {pool.submit(run, command): name for name, command in group.items()}
            for done in as_completed(running):
                name = running[done]
                passed, output, seconds = done.result()
                state = "passed" if passed else "FAILED"
                print(f"\n=== {name}: {state} ({seconds:.1f}s)\n{output}")
                if not passed:
                    failed.append(name)
    if skip_dataset:
        for name in sorted(DATASET):
            print(f"\n=== {name}: SKIPPED, because of --skip-dataset")
    print(f"\nFailed: {', '.join(failed)}" if failed else "\nAll checks passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
