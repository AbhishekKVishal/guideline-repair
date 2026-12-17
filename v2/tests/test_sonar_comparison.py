from hybrid_repair.evaluation.sonar_comparison import (
    SonarSnapshot,
    compare_snapshots,
    write_comparison_report,
    write_snapshot_report,
)


def _snapshot(label: str, issues: list[tuple[str, str]]) -> SonarSnapshot:
    return SonarSnapshot(
        project_key="p",
        label=label,
        scanned_at="now",
        sonarqube_version="26",
        profiles={"py": "Sonar way comprehensive", "js": "Sonar way"},
        measures={"code_smells": str(len(issues))},
        issues=[
            {
                "rule": rule,
                "file": path,
                "line": 1,
                "severity": "MAJOR",
                "type": "CODE_SMELL",
                "message": "m",
            }
            for rule, path in issues
        ],
    )


def test_comparison_counts_fixes_and_new_issues_per_rule_and_file(tmp_path):
    before = _snapshot("before", [("S117", "a.py"), ("S117", "a.py"), ("S1192", "b.py")])
    after = _snapshot("after", [("S117", "a.py"), ("S3776", "b.py")])
    comparison = compare_snapshots(before, after)
    assert comparison["issues_before"] == 3 and comparison["issues_after"] == 2
    assert comparison["issues_fixed"] == 2
    assert comparison["issues_introduced"] == 1
    by_rule = {row["rule"]: row["change"] for row in comparison["by_rule"]}
    assert by_rule == {"S117": -1, "S1192": -1, "S3776": 1}

    write_snapshot_report(before, tmp_path)
    report = write_comparison_report(before, after, comparison, tmp_path)
    assert "Issues before: **3**" in report.read_text(encoding="utf-8")
    assert SonarSnapshot.from_file(tmp_path / "before.json").issues == before.issues
