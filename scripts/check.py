"""Run every code check at once: uv run python scripts/check.py

The checks only read the code, so they run side by side. Each one's output is printed
in full when it finishes. The exit code is 1 if any check fails.
"""

import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Two ruff processes sharing one cache collide on Windows, so both run without it.
CHECKS = {
    "lint": ["ruff", "check", "--no-cache", "."],
    "format": ["ruff", "format", "--check", "--no-cache", "."],
    "types": ["mypy"],
    "tests": ["pytest", "-q"],
}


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
    failed = []
    with ThreadPoolExecutor() as pool:
        running = {pool.submit(run, command): name for name, command in CHECKS.items()}
        for done in as_completed(running):
            name = running[done]
            passed, output, seconds = done.result()
            print(f"\n=== {name}: {'passed' if passed else 'FAILED'} ({seconds:.1f}s)\n{output}")
            if not passed:
                failed.append(name)
    print(f"\nFailed: {', '.join(failed)}" if failed else "\nAll checks passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
