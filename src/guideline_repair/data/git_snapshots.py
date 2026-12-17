"""Read file contents at historical commits from a bare clone, with blob-level caching."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path


class GitSnapshotError(RuntimeError):
    pass


def clone_bare(url: str, target: Path) -> Path:
    """Create a bare mirror once; history is needed to read pinned release commits."""
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "clone", "--quiet", "--bare", url, str(target)], check=True)
    return target


@dataclass
class SnapshotReader:
    """Efficient historical reads through one long-lived ``git cat-file --batch`` process."""

    repository: Path
    _process: subprocess.Popen | None = field(default=None, init=False, repr=False)

    def __enter__(self) -> SnapshotReader:
        self._process = subprocess.Popen(
            ["git", "-C", str(self.repository), "cat-file", "--batch"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
        return self

    def __exit__(self, *_exc: object) -> None:
        if self._process:
            self._process.stdin.close()
            self._process.wait(timeout=30)
            self._process.stdout.close()

    def list_files(self, commit: str) -> dict[str, str]:
        """Map path to blob id for every file at a commit; empty if the commit is missing."""
        completed = subprocess.run(
            ["git", "-C", str(self.repository), "ls-tree", "-r", "-z", commit],
            capture_output=True,
            check=False,
        )
        if completed.returncode != 0:
            return {}
        files: dict[str, str] = {}
        for entry in completed.stdout.split(b"\0"):
            if not entry:
                continue
            metadata, path = entry.split(b"\t", 1)
            kind_and_id = metadata.split()
            if kind_and_id[1] == b"blob":
                files[path.decode("utf-8", errors="replace")] = kind_and_id[2].decode()
        return files

    def renames_between(self, old_commit: str, new_commit: str) -> dict[str, str]:
        """Map old path to new path for files git detects as renamed between two commits."""
        completed = subprocess.run(
            [
                "git",
                "-C",
                str(self.repository),
                "diff",
                "--name-status",
                "--find-renames",
                # Whole-directory moves such as jinja2/ to src/jinja2/ produce many renames.
                "-l0",
                "-z",
                "--diff-filter=R",
                old_commit,
                new_commit,
            ],
            capture_output=True,
            check=False,
        )
        if completed.returncode != 0:
            return {}
        fields = completed.stdout.decode("utf-8", errors="replace").split("\0")
        return {
            fields[index + 1]: fields[index + 2]
            for index in range(0, len(fields) - 2, 3)
            if fields[index].startswith("R")
        }

    def read_blob(self, blob_id: str) -> str:
        assert self._process is not None, "use SnapshotReader as a context manager"
        self._process.stdin.write(f"{blob_id}\n".encode())
        self._process.stdin.flush()
        header = self._process.stdout.readline().decode().split()
        if len(header) < 3 or header[1] == "missing":
            raise GitSnapshotError(f"Missing blob {blob_id}")
        size = int(header[2])
        content = self._process.stdout.read(size)
        self._process.stdout.read(1)  # Trailing newline after each object.
        return content.decode("utf-8", errors="replace")
