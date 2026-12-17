"""Real JavaScript functions with analyser-derived labels, read from bare clones as data."""

from __future__ import annotations

import json
import re
import shutil
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from guideline_repair.analysis.javascript_analyser import eslint_directory_messages
from guideline_repair.analysis.javascript_syntax import extract_functions
from guideline_repair.data.git_snapshots import SnapshotReader, clone_bare
from guideline_repair.paths import (
    CONFIG_DIR,
    PROCESSED_DATA_DIR,
    RAW_DATA_DIR,
    WORKSPACE_DIR,
)

PINS_PATH = RAW_DATA_DIR / "javascript_repository_pins.json"
CORPUS_PATH = PROCESSED_DATA_DIR / "javascript_functions.parquet"
MIRRORS_DIR = WORKSPACE_DIR / "mirrors_javascript"
EXTRACT_DIR = WORKSPACE_DIR / "javascript_corpus"

_EXCLUDED_PATH = re.compile(
    r"(^|/)(tests?|__tests__|spec|specs|dist|build|vendor|node_modules|docs?|examples?|benchmarks?"
    r"|fixtures?|coverage|website)(/|$)|\.min\.js$|\.bundle\.js$"
)
MAX_FILE_BYTES = 300_000
MINIMUM_FUNCTION_LINES = 3
MAXIMUM_FUNCTION_LINES = 200


def load_rule_config() -> dict:
    return yaml.safe_load((CONFIG_DIR / "javascript_rules.yaml").read_text(encoding="utf-8"))


def _repository_name(url: str) -> str:
    return url.rstrip("/").rsplit("/", 1)[1].removesuffix(".git")


def _head_commit(reader: SnapshotReader) -> str:
    import subprocess

    return subprocess.run(
        ["git", "-C", str(reader.repository), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def extract_repository(url: str, pins: dict[str, str]) -> tuple[str, Path]:
    """Write a repository's production JavaScript to a plain directory, for the linter."""
    name = _repository_name(url)
    mirror = clone_bare(url, MIRRORS_DIR / f"{name}.git")
    target = EXTRACT_DIR / name
    with SnapshotReader(mirror) as reader:
        commit = pins.setdefault(name, _head_commit(reader))
        if target.exists():
            shutil.rmtree(target)
        for path, blob in reader.list_files(commit).items():
            if not path.endswith(".js") or _EXCLUDED_PATH.search(path):
                continue
            content = reader.read_blob(blob)
            if len(content) > MAX_FILE_BYTES:
                continue
            destination = target / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(content, encoding="utf-8")
    return name, target


def label_functions(repository: str, directory: Path, rule_ids: Sequence[str]) -> list[dict]:
    """One row per function, with a 0/1 column per rule.

    A finding belongs to the innermost function containing its line. A rule that fires on
    a function header (complexity, max-params) lands on that same function.
    """
    wanted = set(rule_ids)
    rows: list[dict] = []
    for file_path, messages in eslint_directory_messages(directory).items():
        try:
            source = file_path.read_text(encoding="utf-8")
        except OSError:
            continue
        functions = sorted(extract_functions(source), key=lambda item: item.start_line)
        counts = [dict.fromkeys(wanted, 0) for _ in functions]
        for message in messages:
            rule = message.get("ruleId")
            line = message.get("line")
            if rule not in wanted or line is None:
                continue
            owner = None
            for index, function in enumerate(functions):
                if function.start_line <= line <= function.end_line:
                    owner = index
            if owner is not None:
                counts[owner][rule] = 1
        relative = file_path.relative_to(directory.resolve()).as_posix()
        for function, labels in zip(functions, counts, strict=True):
            length = function.end_line - function.start_line + 1
            if MINIMUM_FUNCTION_LINES <= length <= MAXIMUM_FUNCTION_LINES:
                rows.append(
                    {
                        "repository": repository,
                        "file_path": relative,
                        "function_name": function.name,
                        "start_line": function.start_line,
                        "source": function.source,
                        **labels,
                    }
                )
    return rows


def build_corpus() -> pd.DataFrame:
    config = load_rule_config()
    rule_ids = [item["id"] for item in config["rules"]]
    pins = json.loads(PINS_PATH.read_text(encoding="utf-8")) if PINS_PATH.exists() else {}
    frames = []
    for split, urls in (
        ("evaluation", config["evaluation_repositories"]),
        ("training", config["training_repositories"]),
    ):
        for url in urls:
            name, directory = extract_repository(url, pins)
            frames.append(pd.DataFrame(label_functions(name, directory, rule_ids)).assign(split=split))
    PINS_PATH.parent.mkdir(parents=True, exist_ok=True)
    PINS_PATH.write_text(json.dumps(pins, indent=2), encoding="utf-8")
    corpus = pd.concat(frames, ignore_index=True).drop_duplicates("source")
    CORPUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    corpus.to_parquet(CORPUS_PATH)
    return corpus


def sample_evaluation_set(
    corpus: pd.DataFrame, rule_ids: Sequence[str], size: int, seed: int
) -> pd.DataFrame:
    """Choose the held-out functions: rare rules first, then random to reach ``size``.

    A uniform sample of 400 would hold almost no positives for rare rules, which would make
    their F1 meaningless. Sampling up to ``size / (2 * rules)`` positives per rule, then
    filling at random, keeps about half the set at the natural mix.
    """
    pool = corpus[corpus["split"] == "evaluation"]
    generator = np.random.default_rng(seed)
    per_rule = max(1, size // (2 * len(rule_ids)))
    chosen: set[int] = set()
    for rule in sorted(rule_ids, key=lambda item: pool[item].sum()):
        positives = pool.index[pool[rule] == 1]
        count = min(per_rule, len(positives))
        if count:
            chosen.update(int(item) for item in generator.choice(positives, count, replace=False))
    remaining = pool.index.difference(sorted(chosen))
    fill = min(size - len(chosen), len(remaining))
    if fill > 0:
        chosen.update(int(item) for item in generator.choice(remaining, fill, replace=False))
    return pool.loc[sorted(chosen)]
