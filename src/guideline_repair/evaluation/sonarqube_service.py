"""Run the portable SonarQube server and scanner, and read scan results over its web API."""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import requests

from guideline_repair.paths import CREDENTIALS_DIR, TOOLS_DIR

BASE_URL = os.environ.get("SONARQUBE_URL", "http://localhost:9000")
CREDENTIALS_FILE = CREDENTIALS_DIR / "sonarqube_local.json"
STARTUP_TIMEOUT_SECONDS = 420
SCAN_TIMEOUT_SECONDS = 1800
PAGE_SIZE = 500
# The web API refuses to page past this many results for one query.
RESULT_WINDOW = 10_000
# The server's default, "Sonar way core", covers only 4.6% of the dataset's findings and omits
# S117, S1192 and S3776, the rules most common in the baseline paper [1]. This profile covers
# 100% of the dataset's findings, so scans measure the same rules the model was trained on.
PINNED_PYTHON_PROFILE = "Sonar way comprehensive"


def _only_match(pattern: str) -> Path:
    matches = sorted(TOOLS_DIR.glob(pattern))
    if not matches:
        raise FileNotFoundError(
            f"{pattern} not found under {TOOLS_DIR}; run scripts/install_portable_tools.py sonar"
        )
    return matches[-1]


def java_home() -> Path:
    return _only_match("jdk-*")


def sonarqube_home() -> Path:
    return _only_match("sonarqube-*")


def scanner_executable() -> Path:
    return _only_match("sonar-scanner-*") / "bin" / "sonar-scanner.bat"


def _java_environment() -> dict[str, str]:
    environment = dict(os.environ)
    environment["JAVA_HOME"] = str(java_home())
    environment["SONAR_JAVA_PATH"] = str(java_home() / "bin" / "java.exe")
    environment["PATH"] = f"{java_home() / 'bin'}{os.pathsep}{environment.get('PATH', '')}"
    return environment


def server_status() -> str | None:
    try:
        response = requests.get(f"{BASE_URL}/api/system/status", timeout=5)
        return response.json().get("status")
    except (requests.RequestException, ValueError):
        return None


def start_server() -> None:
    """Start SonarQube if it is not running, and block until it reports UP."""
    if server_status() == "UP":
        return
    if server_status() is None:
        home = sonarqube_home()
        launcher = next((home / "lib").glob("sonar-application-*.jar"))
        log_path = home / "logs" / "launcher.out"
        log_path.parent.mkdir(exist_ok=True)
        with log_path.open("ab") as log:
            subprocess.Popen(
                [str(java_home() / "bin" / "java.exe"), "-jar", str(launcher)],
                cwd=home,
                env=_java_environment(),
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS,
            )
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if server_status() == "UP":
            return
        time.sleep(5)
    raise TimeoutError(f"SonarQube did not start; see {sonarqube_home() / 'logs'}")


def stop_server() -> None:
    credentials = load_or_create_credentials()
    requests.post(
        f"{BASE_URL}/api/system/stop",
        auth=(credentials.login, credentials.password),
        timeout=30,
    )


@dataclass(frozen=True)
class SonarCredentials:
    login: str
    password: str
    token: str


def load_or_create_credentials() -> SonarCredentials:
    """Replace the default admin password with a random local one and mint a scan token."""
    if CREDENTIALS_FILE.exists():
        return SonarCredentials(**json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8")))

    password = secrets.token_urlsafe(24) + "aA1!"
    response = requests.post(
        f"{BASE_URL}/api/users/change_password",
        auth=("admin", "admin"),
        data={"login": "admin", "previousPassword": "admin", "password": password},
        timeout=30,
    )
    response.raise_for_status()
    response = requests.post(
        f"{BASE_URL}/api/user_tokens/generate",
        auth=("admin", password),
        data={"name": "guideline-repair-evaluation", "type": "GLOBAL_ANALYSIS_TOKEN"},
        timeout=30,
    )
    response.raise_for_status()
    credentials = SonarCredentials("admin", password, response.json()["token"])
    CREDENTIALS_DIR.mkdir(exist_ok=True)
    CREDENTIALS_FILE.write_text(json.dumps(credentials.__dict__), encoding="utf-8")
    return credentials


@dataclass(frozen=True)
class ScanEnvironment:
    """Version and quality profile; the proposal requires these be pinned and reported."""

    sonarqube_version: str
    python_profile: str
    javascript_profile: str


class SonarQubeClient:
    def __init__(self, python_profile: str = PINNED_PYTHON_PROFILE) -> None:
        self.credentials = load_or_create_credentials()
        self.session = requests.Session()
        self.session.auth = (self.credentials.login, self.credentials.password)
        self._use_python_profile(python_profile)

    def _use_python_profile(self, profile: str) -> None:
        """Pin the rule set before any scan, since a scan's meaning depends entirely on it."""
        response = self.session.post(
            f"{BASE_URL}/api/qualityprofiles/set_default",
            data={"language": "py", "qualityProfile": profile},
            timeout=30,
        )
        response.raise_for_status()

    def _get(self, endpoint: str, **params: object) -> dict:
        response = self.session.get(f"{BASE_URL}/api/{endpoint}", params=params, timeout=60)
        response.raise_for_status()
        return response.json()

    def environment(self) -> ScanEnvironment:
        version = self.session.get(f"{BASE_URL}/api/server/version", timeout=30).text.strip()
        profiles = self._get("qualityprofiles/search", defaults="true")["profiles"]
        by_language = {item["language"]: item["name"] for item in profiles}
        return ScanEnvironment(version, by_language.get("py", ""), by_language.get("js", ""))

    def scan(self, project_key: str, source_dir: Path, exclusions: str = "") -> None:
        """Run one full scan and wait for the server to finish processing it."""
        report_file = source_dir / ".scannerwork" / "report-task.txt"
        report_file.unlink(missing_ok=True)
        command = [
            "cmd",
            "/c",
            str(scanner_executable()),
            f"-Dsonar.projectKey={project_key}",
            f"-Dsonar.projectName={project_key}",
            "-Dsonar.sources=.",
            f"-Dsonar.host.url={BASE_URL}",
            f"-Dsonar.token={self.credentials.token}",
            "-Dsonar.scm.disabled=true",
            "-Dsonar.sourceEncoding=UTF-8",
            "-Dsonar.python.version=3.13",
            "-Dsonar.exclusions=**/.venv/**,**/node_modules/**,**/.scannerwork/**"
            + (f",{exclusions}" if exclusions else ""),
        ]
        completed = subprocess.run(
            command,
            cwd=source_dir,
            env=_java_environment(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=SCAN_TIMEOUT_SECONDS,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"Scanner failed for {project_key}:\n{completed.stdout[-3000:]}\n{completed.stderr}"
            )
        properties = dict(
            line.split("=", 1)
            for line in report_file.read_text(encoding="utf-8").splitlines()
            if "=" in line
        )
        self._wait_for_task(properties["ceTaskId"])

    def _wait_for_task(self, task_id: str) -> None:
        deadline = time.monotonic() + SCAN_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            task = self._get("ce/task", id=task_id)["task"]
            if task["status"] == "SUCCESS":
                return
            if task["status"] in {"FAILED", "CANCELED"}:
                raise RuntimeError(f"Scan task {task_id} ended as {task['status']}: {task}")
            time.sleep(3)
        raise TimeoutError(f"Scan task {task_id} did not finish")

    def _issues_page_window(self, base_params: dict) -> list[dict]:
        issues: list[dict] = []
        page = 1
        while True:
            payload = self._get("issues/search", ps=PAGE_SIZE, p=page, **base_params)
            issues.extend(payload["issues"])
            total = payload.get("paging", {}).get("total", payload.get("total", 0))
            if page * PAGE_SIZE >= min(total, RESULT_WINDOW):
                return issues
            page += 1

    def fetch_issues(self, project_key: str) -> list[dict]:
        """All open issues in a project, split by rule when above the API's 10k window."""
        base = {
            "componentKeys": project_key,
            "issueStatuses": "OPEN,CONFIRMED",
            "additionalFields": "rules",
        }
        first = self._get("issues/search", ps=1, **base)
        total = first.get("paging", {}).get("total", first.get("total", 0))
        if total < RESULT_WINDOW:
            return self._issues_page_window(base)
        facet = self._get("issues/search", ps=1, facets="rules", **base)["facets"][0]["values"]
        issues: list[dict] = []
        for value in facet:
            issues.extend(self._issues_page_window({**base, "rules": value["val"]}))
        return issues

    def delete_project(self, project_key: str) -> None:
        response = self.session.post(
            f"{BASE_URL}/api/projects/delete", data={"project": project_key}, timeout=60
        )
        if response.status_code not in (204, 404):
            response.raise_for_status()

    def rule_descriptions(self, language: str = "py") -> list[dict]:
        """Rule text from the server, used to ground repairs in SonarQube's own guidance."""
        rules: list[dict] = []
        page = 1
        while True:
            payload = self._get(
                "rules/search",
                languages=language,
                ps=PAGE_SIZE,
                p=page,
                f="name,htmlDesc,severity,sysTags,mdDesc,descriptionSections,cleanCodeAttribute",
            )
            rules.extend(payload["rules"])
            if page * PAGE_SIZE >= payload["total"]:
                return rules
            page += 1
