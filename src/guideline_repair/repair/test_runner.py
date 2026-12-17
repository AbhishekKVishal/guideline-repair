"""Run a project's test suite and compare results against its pre-repair baseline."""

from __future__ import annotations

import subprocess
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

DEFAULT_TIMEOUT_SECONDS = 900


@dataclass(frozen=True)
class TestRunResult:
    passed: frozenset[str] = field(default_factory=frozenset)
    failed: frozenset[str] = field(default_factory=frozenset)
    collection_error: bool = False
    timed_out: bool = False
    output_tail: str = ""

    @property
    def total(self) -> int:
        return len(self.passed) + len(self.failed)

    @property
    def pass_rate(self) -> float:
        return len(self.passed) / self.total if self.total else 0.0


def parse_junit(report_path: Path) -> tuple[set[str], set[str]]:
    """Split JUnit test cases into passed and failed; skipped tests count as neither."""
    root = ElementTree.parse(report_path).getroot()
    passed: set[str] = set()
    failed: set[str] = set()
    for case in root.iter("testcase"):
        name = f"{case.get('classname', '')}::{case.get('name', '')}"
        if case.find("failure") is not None or case.find("error") is not None:
            failed.add(name)
        elif case.find("skipped") is None:
            passed.add(name)
    return passed, failed


class PytestRunner:
    """Run pytest with a given interpreter so subject dependencies stay isolated."""

    def __init__(
        self,
        python_executable: Path,
        project_dir: Path,
        test_arguments: tuple[str, ...] = (),
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self.python_executable = python_executable
        self.project_dir = project_dir
        self.test_arguments = test_arguments
        self.timeout_seconds = timeout_seconds

    def run(self) -> TestRunResult:
        with TemporaryDirectory() as temporary:
            report = Path(temporary) / "junit.xml"
            command = [
                str(self.python_executable),
                "-m",
                "pytest",
                "-q",
                "--no-header",
                "-p",
                "no:cacheprovider",
                f"--junitxml={report}",
                *self.test_arguments,
            ]
            try:
                completed = subprocess.run(
                    command,
                    cwd=self.project_dir,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=self.timeout_seconds,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                return TestRunResult(timed_out=True, output_tail="Test suite timed out.")
            tail = completed.stdout[-2500:]
            if not report.exists():
                return TestRunResult(collection_error=True, output_tail=tail)
            passed, failed = parse_junit(report)
            # Exit code 2 and above means pytest itself could not run the session cleanly.
            collection_error = completed.returncode >= 2 and not passed
            return TestRunResult(
                frozenset(passed), frozenset(failed), collection_error, False, tail
            )


def new_failures(baseline: TestRunResult, current: TestRunResult) -> list[str]:
    """Tests that passed before the patch and do not pass now.

    Comparing against the baseline matters: many projects have tests that already fail
    on a given platform, and a patch should not be blamed for those.
    """
    if current.collection_error or current.timed_out:
        return ["<test session did not complete>"]
    return sorted(baseline.passed - current.passed)
