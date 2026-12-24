#!/usr/bin/env python3
"""Run the local, headless moving-core and scheduler contract tier."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
TESTS = (
    "tests/test_reconcile.py",
    "tests/test_scheduler.py",
    "tests/test_queued_workflow.py",
    "tests/test_sweep.py",
    "tests/test_repository_registry.py",
    "tests/test_results.py",
    "tests/test_onboarding.py",
)


def main() -> int:
    command = [sys.executable, "-m", "pytest", "-q", *TESTS]
    return subprocess.run(command, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
