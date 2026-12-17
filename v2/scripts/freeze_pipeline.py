"""Freeze the repair pipeline before a held-out evaluation, and check it is still frozen.

A held-out result means something only if the pipeline was fixed before the held-out
project existed. ``freeze`` records a SHA-256 of every file that decides how the pipeline
behaves (version 2's and version 1's source, the configs, the evaluation script, the trained
detector, the checker's ESLint package pins) together with the ruff version and the LLM
model name. ``verify`` recomputes them and lists every difference.

The LLM itself cannot be frozen: the manifest records the model name and temperature, but the
provider may change the model behind that name.

Usage:
    python v2/scripts/freeze_pipeline.py freeze            # writes v2/reports/freeze/<time>.json
    python v2/scripts/freeze_pipeline.py verify path\\to\\manifest.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from hybrid_repair.paths import CONFIG_DIR, MODELS_DIR, REPORTS_DIR, REPOSITORY_ROOT, V2_ROOT
from hybrid_repair.settings import load_settings

TRACKED = [
    (V2_ROOT / "src", "*.py"),
    (REPOSITORY_ROOT / "src", "*.py"),  # version 1 code that version 2 imports
    (CONFIG_DIR, "*"),
    (REPOSITORY_ROOT / "configs", "*"),
    (V2_ROOT / "scripts", "run_hybrid_evaluation.py"),
    (MODELS_DIR, "*"),
    (REPOSITORY_ROOT / ".tools" / "eslint-repair", "package.json"),
]
FREEZE_DIR = REPORTS_DIR / "freeze"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _files() -> list[Path]:
    files = set()
    for directory, pattern in TRACKED:
        if directory.is_file():
            files.add(directory)
            continue
        for path in directory.rglob(pattern):
            if path.is_file() and "__pycache__" not in path.parts:
                files.add(path)
    return sorted(files)


def _ruff_version() -> str:
    completed = subprocess.run(
        [sys.executable, "-m", "ruff", "--version"], capture_output=True, text=True, check=False
    )
    return completed.stdout.strip()


def manifest() -> dict:
    repair = load_settings()["repair"]
    return {
        "llm_model": repair["model"],
        "llm_temperature": repair["temperature"],
        "ruff": _ruff_version(),
        "files": {path.relative_to(REPOSITORY_ROOT).as_posix(): _sha256(path) for path in _files()},
    }


def differences(frozen: dict, current: dict) -> list[str]:
    found = [
        f"{key}: {frozen[key]!r} -> {current[key]!r}"
        for key in ("llm_model", "llm_temperature", "ruff")
        if frozen[key] != current[key]
    ]
    old, new = frozen["files"], current["files"]
    found += [f"removed: {name}" for name in sorted(old.keys() - new.keys())]
    found += [f"added: {name}" for name in sorted(new.keys() - old.keys())]
    found += [
        f"changed: {name}" for name in sorted(old.keys() & new.keys()) if old[name] != new[name]
    ]
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("freeze", help="record the pipeline's current state")
    verify = commands.add_parser("verify", help="compare the pipeline with a manifest")
    verify.add_argument("manifest", type=Path)
    arguments = parser.parse_args()

    if arguments.command == "freeze":
        data = {"frozen_at": datetime.now().isoformat(timespec="seconds"), **manifest()}
        FREEZE_DIR.mkdir(parents=True, exist_ok=True)
        path = FREEZE_DIR / f"pipeline-{datetime.now():%Y%m%d-%H%M%S}.json"
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"Froze {len(data['files'])} files: {path}")
        return
    frozen = json.loads(arguments.manifest.read_text(encoding="utf-8"))
    found = differences(frozen, manifest())
    if found:
        print(f"The pipeline differs from {arguments.manifest.name}:")
        print("\n".join(f"  {item}" for item in found))
        sys.exit(1)
    print(f"Unchanged since {frozen['frozen_at']}: {len(frozen['files'])} files match.")


if __name__ == "__main__":
    main()
