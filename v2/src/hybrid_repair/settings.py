"""Load the version 2 settings file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from hybrid_repair.paths import CONFIG_PATH


@lru_cache(maxsize=4)
def load_settings(path: Path = CONFIG_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))
