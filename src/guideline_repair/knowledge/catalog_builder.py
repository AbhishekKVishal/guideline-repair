"""Build the guideline catalogue from each tool's own published rule text.

Nothing here is written by hand except two radon/bandit fallbacks: rule text comes from
``ruff rule --all``, bandit's plugin documentation, the PEP 8 source, ESLint and SonarJS
rule metadata, and a running SonarQube server.
"""

from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

import requests

from guideline_repair.knowledge.rule_retriever import CATALOG_DIR, GuidelineEntry
from guideline_repair.paths import TOOLS_DIR

PEP8_SOURCE_URL = "https://raw.githubusercontent.com/python/peps/main/peps/pep-0008.rst"
ESLINT_HOME = TOOLS_DIR / "eslint"
_HTML_TAG = re.compile(r"<[^>]+>")

_EXPORT_ESLINT_RULES = """\
import eslintInternals from "eslint/use-at-your-own-risk";
import sonarjs from "eslint-plugin-sonarjs";
const out = [];
for (const [id, rule] of eslintInternals.builtinRules) {
  out.push({ id, source: "ESLint", meta: rule.meta });
}
for (const [id, rule] of Object.entries(sonarjs.rules)) {
  out.push({ id: `sonarjs/${id}`, source: "SonarJS", meta: rule.meta });
}
console.log(JSON.stringify(out.map(({ id, source, meta }) => ({
  id, source,
  description: meta?.docs?.description ?? "",
  url: meta?.docs?.url ?? "",
  messages: meta?.messages ?? {},
}))));
"""


def split_ruff_explanation(explanation: str) -> tuple[str, str]:
    """Separate a ruff explanation into its prose and its ``## Example`` section."""
    match = re.search(r"^## Example\b", explanation, flags=re.MULTILINE)
    if not match:
        return explanation.strip(), ""
    rest = explanation[match.end() :]
    next_section = re.search(r"^## (?!Example|Use instead)", rest, flags=re.MULTILINE)
    example = rest[: next_section.start()] if next_section else rest
    prose = explanation[: match.start()]
    if next_section:
        prose += rest[next_section.start() :]
    return prose.strip(), example.strip()


def ruff_entries() -> list[GuidelineEntry]:
    completed = subprocess.run(
        [sys.executable, "-m", "ruff", "rule", "--all", "--output-format=json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    entries = []
    for rule in json.loads(completed.stdout):
        prose, example = split_ruff_explanation(rule.get("explanation") or "")
        entries.append(
            GuidelineEntry(
                rule["code"],
                "ruff",
                rule["name"],
                prose or rule.get("message_formats", [""])[0],
                example,
            )
        )
    return entries


def bandit_entries() -> list[GuidelineEntry]:
    from bandit.core.extension_loader import MANAGER

    entries: dict[str, GuidelineEntry] = {}
    for plugin in MANAGER.plugins:
        documentation = (plugin.plugin.__doc__ or plugin.name).strip()
        identifier = getattr(plugin.plugin, "_test_id", None)
        if identifier:
            entries[identifier] = GuidelineEntry(identifier, "bandit", plugin.name, documentation)
    for blacklist in MANAGER.blacklist.values():
        for item in blacklist:
            entries[item["id"]] = GuidelineEntry(
                item["id"],
                "bandit",
                item["name"],
                item.get("message", "").format(name=item["name"]),
            )
    return list(entries.values())


def radon_entries() -> list[GuidelineEntry]:
    return [
        GuidelineEntry(
            "RADON-CC",
            "radon",
            "cyclomatic-complexity",
            "Cyclomatic complexity counts the independent paths through a function. Functions "
            "above 10 are hard to test and maintain. Reduce it by extracting helper functions, "
            "replacing nested conditionals with guard clauses, and using lookup tables instead "
            "of long if/elif chains, without changing behaviour.",
        )
    ]


def split_pep8_sections(source: str) -> list[GuidelineEntry]:
    """Split the PEP 8 reStructuredText source into one entry per heading."""
    lines = source.splitlines()
    sections: list[tuple[str, list[str]]] = []
    for index, line in enumerate(lines):
        is_heading = (
            index + 1 < len(lines)
            and re.fullmatch(r"[=\-~'\"]{3,}", lines[index + 1] or "") is not None
            and len(lines[index + 1]) >= len(line) > 0
            and not line.startswith((" ", ".."))
        )
        if is_heading:
            sections.append((line.strip(), []))
        elif sections and not re.fullmatch(r"[=\-~'\"]{3,}", line or ""):
            sections[-1][1].append(line)

    excluded = {"Copyright", "References", "Footnotes", "Introduction"}
    entries = []
    for title, body in sections:
        text = "\n".join(body).strip()
        if title not in excluded and len(text) > 40:
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            entries.append(GuidelineEntry(f"PEP8-{slug}", "PEP 8", title, text))
    return entries


def pep8_entries() -> list[GuidelineEntry]:
    response = requests.get(PEP8_SOURCE_URL, timeout=60)
    response.raise_for_status()
    return split_pep8_sections(response.text)


def javascript_entries() -> list[GuidelineEntry]:
    node = shutil.which("node")
    if node is None or not (ESLINT_HOME / "node_modules").exists():
        raise RuntimeError("Install ESLint first: scripts/install_portable_tools.py eslint")
    script = ESLINT_HOME / "export_rule_metadata.mjs"
    script.write_text(_EXPORT_ESLINT_RULES, encoding="utf-8")
    completed = subprocess.run(
        [node, str(script)],
        cwd=ESLINT_HOME,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    entries = []
    for rule in json.loads(completed.stdout):
        messages = [str(text) for text in rule["messages"].values()]
        text = rule["description"]
        if messages:
            text += "\nThe analyser reports: " + " / ".join(messages)
        if rule["url"]:
            text += f"\nSpecification: {rule['url']}"
        entries.append(GuidelineEntry(rule["id"], rule["source"], rule["id"], text))
    return entries


def _strip_html(markup: str) -> str:
    text = re.sub(r"<pre[^>]*>", "\n```\n", markup)
    text = text.replace("</pre>", "\n```\n")
    text = re.sub(r"</(p|h[1-6]|li|ul)>", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", html.unescape(_HTML_TAG.sub("", text))).strip()


def sonarqube_entries() -> list[GuidelineEntry]:
    """Read Python rule descriptions from the local SonarQube server."""
    from guideline_repair.evaluation.sonarqube_service import SonarQubeClient

    entries = []
    for rule in SonarQubeClient().rule_descriptions("py"):
        sections = {
            section.get("key"): section.get("content", "")
            for section in rule.get("descriptionSections", [])
        }
        body = sections.get("root_cause") or sections.get("default") or rule.get("htmlDesc", "")
        fix = sections.get("how_to_fix", "")
        entries.append(
            GuidelineEntry(
                rule["key"],
                "SonarQube",
                rule.get("name", rule["key"]),
                _strip_html(body),
                _strip_html(fix),
            )
        )
    return entries


def write_catalog_file(
    name: str, entries: Iterable[GuidelineEntry], directory: Path = CATALOG_DIR
) -> int:
    directory.mkdir(parents=True, exist_ok=True)
    count = 0
    with (directory / f"{name}.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
        for entry in entries:
            handle.write(json.dumps(entry.to_dict(), ensure_ascii=False) + "\n")
            count += 1
    return count


def build_catalog() -> dict[str, int]:
    builders = {
        "ruff_rules": ruff_entries,
        "bandit_rules": bandit_entries,
        "radon_rules": radon_entries,
        "pep8_sections": pep8_entries,
        "javascript_rules": javascript_entries,
        "sonarqube_python_rules": sonarqube_entries,
    }
    return {name: write_catalog_file(name, builder()) for name, builder in builders.items()}


if __name__ == "__main__":
    for catalog_name, rule_count in build_catalog().items():
        print(f"{catalog_name}: {rule_count} entries")
