"""Download the third-party tools into ``.tools/`` without touching the system.

Usage:
    python scripts/install_portable_tools.py all
    python scripts/install_portable_tools.py pg-restore sonar eslint
    python scripts/install_portable_tools.py eslint-repair    # v2's static checker
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = PROJECT_ROOT / ".tools"
DATASET_DUMP = PROJECT_ROOT / "data" / "raw" / "python_software_quality_dataset.dump"

DATASET_URL = "https://ndownloader.figshare.com/files/46305388"
POSTGRES_URL = "https://get.enterprisedb.com/postgresql/postgresql-17.6-1-windows-x64-binaries.zip"
JDK_URL = "https://api.adoptium.net/v3/binary/latest/21/ga/windows/x64/jdk/hotspot/normal/eclipse"
SONARQUBE_URL = (
    "https://binaries.sonarsource.com/Distribution/sonarqube/sonarqube-26.10.0.133078.zip"
)
SCANNER_URL = (
    "https://binaries.sonarsource.com/Distribution/sonar-scanner-cli/"
    "sonar-scanner-cli-8.0.1.6346-windows-x64.zip"
)

# SonarJS imports TypeScript and ts-api-utils at load time without declaring them,
# even when only JavaScript is analysed.
ESLINT_PACKAGES = [
    "eslint@9",
    "@eslint/js@9",
    "eslint-plugin-sonarjs@3",
    "globals@16",
    "typescript@5",
    "ts-api-utils@2",
]
# Version 2's repair checker, kept apart so the oracle above never changes. Exact versions,
# so the checker's findings are reproducible; its config is v2/configs/eslint_repair.config.mjs.
ESLINT_REPAIR_PACKAGES = [
    "eslint@9.39.5",
    "@eslint/js@9.39.4",
    "eslint-plugin-sonarjs@3.0.7",
    "eslint-plugin-unicorn@65.0.0",
    "typescript-eslint@8.72.1",
    "globals@16.5.0",
    "typescript@5.9.3",
    "ts-api-utils@2.5.0",
]
ESLINT_CONFIG = """\
import js from "@eslint/js";
import globals from "globals";
import sonarjs from "eslint-plugin-sonarjs";

// The rule set used by the analyser and as the oracle for synthetic-data validation.
export default [
  js.configs.recommended,
  sonarjs.configs.recommended,
  {
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      globals: { ...globals.browser, ...globals.node, ...globals.jest, ...globals.mocha },
    },
    rules: {
      "eqeqeq": "error",
      "no-var": "error",
      "prefer-const": "error",
      "no-eval": "error",
      "no-implied-eval": "error",
      "no-throw-literal": "error",
      "no-shadow": "error",
      "no-param-reassign": "error",
      "no-return-await": "error",
      "no-else-return": "error",
      "no-nested-ternary": "error",
      "no-unneeded-ternary": "error",
      "no-console": "warn",
      "max-depth": ["error", 4],
      "max-params": ["error", 5],
      "complexity": ["error", 15],
      "curly": "error",
      "dot-notation": "error",
      "no-unused-vars": "error",
      "no-empty": "error",
      "sonarjs/cognitive-complexity": ["error", 15],
      "sonarjs/no-duplicate-string": "error",
      "sonarjs/no-collapsible-if": "error",
    },
  },
];
"""


def download(url: str, target: Path) -> None:
    print(f"Downloading {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "guideline-repair-setup"})
    target.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(request) as response, target.open("wb") as handle:
        shutil.copyfileobj(response, handle, length=1024 * 1024)


def download_and_unpack(url: str, name: str, members: tuple[str, ...] = ()) -> None:
    archive = TOOLS_DIR / f"{name}.zip"
    download(url, archive)
    with zipfile.ZipFile(archive) as bundle:
        selected = [item for item in bundle.namelist() if not members or item.startswith(members)]
        bundle.extractall(TOOLS_DIR, members=selected)
    archive.unlink()


def install_dataset() -> None:
    if DATASET_DUMP.exists():
        print(f"{DATASET_DUMP} already exists")
        return
    download(DATASET_URL, DATASET_DUMP)


def install_pg_restore() -> None:
    if (TOOLS_DIR / "pgsql" / "bin" / "pg_restore.exe").exists():
        print("pg_restore already installed")
        return
    # pg_restore and the DLLs it needs are enough: the dump is decoded without a server.
    download_and_unpack(POSTGRES_URL, "postgresql", ("pgsql/bin/",))


def install_sonar() -> None:
    if not list(TOOLS_DIR.glob("jdk-*")):
        download_and_unpack(JDK_URL, "jdk")
    if not list(TOOLS_DIR.glob("sonarqube-*")):
        download_and_unpack(SONARQUBE_URL, "sonarqube")
    if not list(TOOLS_DIR.glob("sonar-scanner-*")):
        download_and_unpack(SCANNER_URL, "sonar-scanner")


def install_eslint() -> None:
    home = TOOLS_DIR / "eslint"
    home.mkdir(parents=True, exist_ok=True)
    (home / "eslint.config.mjs").write_text(ESLINT_CONFIG, encoding="utf-8")
    if not (home / "package.json").exists():
        (home / "package.json").write_text(
            '{"name": "guideline-repair-eslint", "private": true, "type": "module"}\n',
            encoding="utf-8",
        )
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if npm is None:
        sys.exit("npm was not found; install Node.js 20 or newer first.")
    subprocess.run(
        [npm, "install", "--no-audit", "--no-fund", "--loglevel=error", *ESLINT_PACKAGES],
        cwd=home,
        check=True,
    )


def install_eslint_repair() -> None:
    home = TOOLS_DIR / "eslint-repair"
    home.mkdir(parents=True, exist_ok=True)
    if not (home / "package.json").exists():
        (home / "package.json").write_text(
            '{"name": "hybrid-repair-eslint", "private": true, "type": "module"}\n',
            encoding="utf-8",
        )
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if npm is None:
        sys.exit("npm was not found; install Node.js 20 or newer first.")
    subprocess.run(
        [
            npm,
            "install",
            "--save-exact",
            "--no-audit",
            "--no-fund",
            "--loglevel=error",
            *ESLINT_REPAIR_PACKAGES,
        ],
        cwd=home,
        check=True,
    )


INSTALLERS = {
    "dataset": install_dataset,
    "pg-restore": install_pg_restore,
    "sonar": install_sonar,
    "eslint": install_eslint,
    "eslint-repair": install_eslint_repair,
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets", nargs="+", choices=[*INSTALLERS, "all"])
    arguments = parser.parse_args()
    targets = list(INSTALLERS) if "all" in arguments.targets else arguments.targets
    TOOLS_DIR.mkdir(exist_ok=True)
    for target in targets:
        INSTALLERS[target]()


if __name__ == "__main__":
    main()
