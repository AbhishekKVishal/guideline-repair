"""Find the Gemini API key.

The key is read from the ``GEMINI_API_KEY`` environment variable if it is set, otherwise from
``.credentials/gemini_api_key.txt``. That folder is git-ignored, so the key is never
committed. ``guideline-repair set-api-key`` (or ``hybrid-repair set-api-key``) writes the file.
"""

from __future__ import annotations

import os
from pathlib import Path

from guideline_repair.paths import CREDENTIALS_DIR

API_KEY_VARIABLE = "GEMINI_API_KEY"
API_KEY_FILE = CREDENTIALS_DIR / "gemini_api_key.txt"

SETUP_INSTRUCTIONS = f"""\
No Gemini API key found. Create one at https://aistudio.google.com/apikey, then either:

  guideline-repair set-api-key           saves it to {API_KEY_FILE}
  $env:{API_KEY_VARIABLE} = "<your key>"     for the current terminal only
"""


class ApiKeyMissingError(RuntimeError):
    """Raised when neither the environment variable nor the key file holds a key."""


def load_api_key() -> str:
    """The key from the environment if set, else from the key file."""
    key = os.environ.get(API_KEY_VARIABLE, "").strip()
    if not key and API_KEY_FILE.exists():
        key = API_KEY_FILE.read_text(encoding="utf-8").strip()
    if not key:
        raise ApiKeyMissingError(SETUP_INSTRUCTIONS)
    return key


def save_api_key(key: str) -> Path:
    key = key.strip()
    if not key:
        raise ValueError("The API key is empty.")
    API_KEY_FILE.parent.mkdir(exist_ok=True)
    API_KEY_FILE.write_text(key + "\n", encoding="utf-8")
    return API_KEY_FILE


def forget_api_key() -> bool:
    """Delete the key file; returns whether one existed."""
    existed = API_KEY_FILE.exists()
    API_KEY_FILE.unlink(missing_ok=True)
    return existed
