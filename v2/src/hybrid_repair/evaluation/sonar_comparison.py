"""SonarQube as the independent judge: scan a project, then compare two scans.

SonarQube plays no part in detection or repair. It runs on the project before and after
the fix, using v1's portable server with the Python profile pinned, and the difference
between the two scans is the result.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from guideline_repair.evaluation.sonarqube_service import BASE_URL, SonarQubeClient, start_server

# The server's default JavaScript profile, "Sonar way core", flags none of var, loose
# equality, nested ternaries or thrown literals. v1 pins "Sonar way comprehensive" for
# Python for the same reason; JavaScript is pinned to match.
PINNED_JAVASCRIPT_PROFILE = "Sonar way comprehensive"

MEASURES = [
    "ncloc",
    "code_smells",
    "bugs",
    "vulnerabilities",
    "security_hotspots",
    "complexity",
    "cognitive_complexity",
    "duplicated_lines_density",
    "sqale_index",
    "sqale_rating",
    "reliability_rating",
    "security_rating",
]


@dataclass
class SonarSnapshot:
    project_key: str
    label: str
    scanned_at: str
    sonarqube_version: str
    profiles: dict[str, str]
    measures: dict[str, str]
    issues: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_file(cls, path: Path) -> SonarSnapshot:
        return cls(**json.loads(path.read_text(encoding="utf-8")))


def _simplify(issue: dict) -> dict:
    component = issue.get("component", "")
    return {
        "rule": issue.get("rule", ""),
        "file": component.split(":", 1)[1] if ":" in component else component,
        "line": issue.get("line"),
        "severity": issue.get("severity", ""),
        "type": issue.get("type", ""),
        "message": issue.get("message", ""),
    }


def scan_project(
    source_dir: Path, project_key: str, label: str, exclusions: str = ""
) -> SonarSnapshot:
    """A fresh scan: the project is deleted first so no earlier issue state carries over."""
    start_server()
    client = SonarQubeClient()  # pins the Python profile
    response = client.session.post(
        f"{BASE_URL}/api/qualityprofiles/set_default",
        data={"language": "js", "qualityProfile": PINNED_JAVASCRIPT_PROFILE},
        timeout=30,
    )
    response.raise_for_status()
    client.delete_project(project_key)
    client.scan(project_key, source_dir, exclusions)
    environment = client.environment()
    response = client.session.get(
        f"{BASE_URL}/api/measures/component",
        params={"component": project_key, "metricKeys": ",".join(MEASURES)},
        timeout=60,
    )
    response.raise_for_status()
    measures = {
        item["metric"]: item.get("value", "")
        for item in response.json()["component"].get("measures", [])
    }
    issues = [_simplify(item) for item in client.fetch_issues(project_key)]
    return SonarSnapshot(
        project_key=project_key,
        label=label,
        scanned_at=datetime.now().isoformat(timespec="seconds"),
        sonarqube_version=environment.sonarqube_version,
        profiles={"py": environment.python_profile, "js": environment.javascript_profile},
        measures=measures,
        issues=sorted(issues, key=lambda item: (item["file"], item["line"] or 0, item["rule"])),
    )


def compare_snapshots(before: SonarSnapshot, after: SonarSnapshot) -> dict:
    """Issue counts before and after, overall, per rule and per file.

    Issues are matched on (rule, file), not line, because fixing code moves lines. Per
    pair, a drop in count is a fix and a rise is a newly introduced issue.
    """
    before_pairs = Counter((item["rule"], item["file"]) for item in before.issues)
    after_pairs = Counter((item["rule"], item["file"]) for item in after.issues)
    fixed = sum(max(0, count - after_pairs[key]) for key, count in before_pairs.items())
    introduced = sum(max(0, count - before_pairs[key]) for key, count in after_pairs.items())

    def counts(snapshot: SonarSnapshot, field_name: str) -> Counter:
        return Counter(item[field_name] for item in snapshot.issues)

    def table(field_name: str) -> list[dict]:
        old, new = counts(before, field_name), counts(after, field_name)
        rows = [
            {field_name: key, "before": old[key], "after": new[key], "change": new[key] - old[key]}
            for key in sorted(set(old) | set(new))
        ]
        return sorted(rows, key=lambda row: (row["change"], -row["before"]))

    total_before, total_after = len(before.issues), len(after.issues)
    return {
        "issues_before": total_before,
        "issues_after": total_after,
        "issues_fixed": fixed,
        "issues_introduced": introduced,
        "reduction_percent": round(100 * (total_before - total_after) / total_before, 1)
        if total_before
        else 0.0,
        "measures": {
            metric: {"before": before.measures.get(metric), "after": after.measures.get(metric)}
            for metric in MEASURES
        },
        "by_rule": table("rule"),
        "by_file": table("file"),
        "by_type": table("type"),
        "by_severity": table("severity"),
    }


def _markdown_table(rows: list[dict]) -> list[str]:
    if not rows:
        return ["(none)"]
    headers = list(rows[0])
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines += ["| " + " | ".join(str(row[key]) for key in headers) + " |" for row in rows]
    return lines


def write_snapshot_report(snapshot: SonarSnapshot, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{snapshot.label}.json").write_text(
        json.dumps(snapshot.to_dict(), indent=2), encoding="utf-8"
    )
    by_rule = Counter(item["rule"] for item in snapshot.issues)
    by_file = Counter(item["file"] for item in snapshot.issues)
    lines = [
        f"# SonarQube report: `{snapshot.project_key}` ({snapshot.label})",
        "",
        f"Scanned {snapshot.scanned_at} with SonarQube {snapshot.sonarqube_version}; "
        f'profiles: Python "{snapshot.profiles.get("py")}", '
        f'JavaScript "{snapshot.profiles.get("js")}".',
        "",
        f"**{len(snapshot.issues)} issues.**",
        "",
        "## Measures",
        "",
        *_markdown_table(
            [{"metric": key, "value": value} for key, value in snapshot.measures.items()]
        ),
        "",
        "## Issues per rule",
        "",
        *_markdown_table([{"rule": key, "issues": value} for key, value in by_rule.most_common()]),
        "",
        "## Issues per file",
        "",
        *_markdown_table([{"file": key, "issues": value} for key, value in by_file.most_common()]),
        "",
        "## All issues",
        "",
        *_markdown_table(
            [
                {
                    "file": item["file"],
                    "line": item["line"],
                    "rule": item["rule"],
                    "severity": item["severity"],
                    "message": item["message"].replace("|", "\\|"),
                }
                for item in snapshot.issues
            ]
        ),
    ]
    path = directory / f"{snapshot.label}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_comparison_report(
    before: SonarSnapshot,
    after: SonarSnapshot,
    comparison: dict,
    directory: Path,
    fix_summary: dict | None = None,
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "comparison.json").write_text(json.dumps(comparison, indent=2), encoding="utf-8")
    lines = [
        f"# Before and after: `{before.project_key}`",
        "",
        f"SonarQube {after.sonarqube_version}, same profiles for both scans "
        f'(Python "{after.profiles.get("py")}", JavaScript "{after.profiles.get("js")}").',
        "",
        f"- Issues before: **{comparison['issues_before']}**",
        f"- Issues after: **{comparison['issues_after']}** "
        f"({comparison['reduction_percent']}% fewer)",
        f"- Fixed: {comparison['issues_fixed']}; "
        f"newly introduced: {comparison['issues_introduced']}",
    ]
    if fix_summary:
        usage = fix_summary["usage"]
        lines += [
            f"- Files: {fix_summary.get('status_counts')}",
            f"- LLM calls: {usage['calls']}, tokens in {usage['prompt_tokens']:,}, "
            f"out {usage['output_tokens']:,}",
        ]
        if fix_summary.get("tests_before") is not None:
            lines.append(
                f"- Tests before: {'pass' if fix_summary['tests_before'] else 'fail'}; "
                f"after: {'pass' if fix_summary['tests_after'] else 'fail'}"
            )
    lines += [
        "",
        "## Measures",
        "",
        *_markdown_table(
            [{"metric": key, **value} for key, value in comparison["measures"].items()]
        ),
        "",
        "## By rule",
        "",
        *_markdown_table(comparison["by_rule"]),
        "",
        "## By file",
        "",
        *_markdown_table(comparison["by_file"]),
        "",
        "## By type",
        "",
        *_markdown_table(comparison["by_type"]),
    ]
    path = directory / "comparison.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
