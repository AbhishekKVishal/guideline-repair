"""Write verified repairs to a dedicated git branch, one commit per file."""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path

from guideline_repair.repair.patch_verifier import write_atomically


class GitWorkspaceError(RuntimeError):
    pass


class GitWorkspace:
    """Keeps repairs off the user's working branch until they choose to merge."""

    def __init__(self, project_dir: Path, branch_name: str | None = None) -> None:
        self.project_dir = project_dir
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        self.branch_name = branch_name or f"guideline-repair/{stamp}"
        self.original_ref: str | None = None

    def _git(self, *arguments: str) -> str:
        completed = subprocess.run(
            ["git", *arguments],
            cwd=self.project_dir,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if completed.returncode != 0:
            raise GitWorkspaceError(f"git {' '.join(arguments)} failed: {completed.stderr.strip()}")
        return completed.stdout.strip()

    def start_branch(self) -> None:
        """Create the repair branch; refuses to run over uncommitted changes."""
        try:
            self._git("rev-parse", "--is-inside-work-tree")
        except (GitWorkspaceError, FileNotFoundError) as error:
            raise GitWorkspaceError(f"{self.project_dir} is not a git repository") from error
        if self._git("status", "--porcelain", "--untracked-files=no"):
            raise GitWorkspaceError(
                "The repository has uncommitted changes to tracked files; "
                "commit or stash them before repairing."
            )
        self.original_ref = self._git("rev-parse", "--abbrev-ref", "HEAD")
        self._git("checkout", "-q", "-b", self.branch_name)

    def commit_file(self, path: Path, content: str, message: str) -> str:
        write_atomically(path, content)
        relative = path.resolve().relative_to(self.project_dir.resolve()).as_posix()
        self._git("add", "--", relative)
        self._git(
            "-c",
            "user.name=guideline-repair",
            "-c",
            "user.email=guideline-repair@localhost",
            "commit",
            "-q",
            "-m",
            message,
        )
        return self._git("rev-parse", "HEAD")

    def restore_original_branch(self) -> None:
        if self.original_ref and self.original_ref != "HEAD":
            self._git("checkout", "-q", self.original_ref)
