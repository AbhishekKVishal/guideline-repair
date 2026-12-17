"""The two reports the tool emits: findings before repair, and what changed after."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from guideline_repair.domain import FileRepairOutcome


def _table_row(*cells: object) -> str:
    return "| " + " | ".join(str(cell).replace("|", "\\|") for cell in cells) + " |"


def render_findings_report(outcomes: Sequence[FileRepairOutcome]) -> str:
    """First report: which guidelines each file violated, in priority order."""
    lines = ["# Guideline findings (before repair)", ""]
    for outcome in outcomes:
        if not outcome.findings_before and not outcome.selected:
            continue
        lines += [f"## {outcome.path}", ""]
        lines.append(_table_row("Priority", "Line", "Rule", "Tool", "Message"))
        lines.append(_table_row("---", "---", "---", "---", "---"))
        priorities = {item.finding: item.priority for item in outcome.selected}
        ordered = sorted(outcome.findings_before, key=lambda item: -priorities.get(item, -1.0))
        for finding in ordered:
            priority = priorities.get(finding)
            shown = f"{priority:.2f}" if priority is not None else "below threshold"
            lines.append(
                _table_row(shown, finding.line, finding.rule_id, finding.tool, finding.message)
            )
        lines.append("")
    if len(lines) == 2:
        lines.append("No findings.")
    return "\n".join(lines)


def render_repair_report(outcomes: Sequence[FileRepairOutcome]) -> str:
    """Second report: what was fixed, newly introduced, and left."""
    fixed = sum(len(item.delta.fixed) for item in outcomes if item.delta)
    introduced = sum(len(item.delta.introduced) for item in outcomes if item.delta)
    left = sum(
        len(item.delta.remaining) if item.delta else len(item.findings_before) for item in outcomes
    )
    calls = sum(item.usage.calls for item in outcomes)
    tokens = sum(item.usage.total_tokens for item in outcomes)
    lines = [
        "# Repair report (after repair)",
        "",
        f"Fixed: **{fixed}**. Newly introduced: **{introduced}**. Left: **{left}**.",
        f"Model calls: {calls}. Tokens: {tokens}.",
        "",
        _table_row("File", "Status", "Attempts", "Fixed", "New", "Left", "Rejected at"),
        _table_row("---", "---", "---", "---", "---", "---", "---"),
    ]
    for item in outcomes:
        if item.status == "clean":
            continue
        delta = item.delta
        lines.append(
            _table_row(
                item.path,
                item.status,
                item.attempts,
                len(delta.fixed) if delta else 0,
                len(delta.introduced) if delta else 0,
                len(delta.remaining) if delta else len(item.findings_before),
                ", ".join(item.rejection_stages) or "-",
            )
        )
    return "\n".join(lines)


def write_reports(outcomes: Sequence[FileRepairOutcome], output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "findings_report.md": render_findings_report(outcomes),
        "repair_report.md": render_repair_report(outcomes),
        "repair_outcomes.json": json.dumps(
            [item.to_dict() for item in outcomes], indent=2, ensure_ascii=False
        ),
    }
    written = []
    for name, content in paths.items():
        target = output_dir / name
        target.write_text(content, encoding="utf-8")
        written.append(target)
    return written
