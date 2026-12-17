import shutil

import pytest

from guideline_repair.analysis.javascript_analyser import ESLINT_ENTRY, run_eslint
from guideline_repair.analysis.javascript_syntax import extract_functions, has_syntax_error
from guideline_repair.analysis.python_analysers import run_bandit, run_radon, run_ruff
from guideline_repair.analysis.python_symbols import locate_symbol


def test_ruff_reports_rule_and_enclosing_symbol(tmp_path):
    path = tmp_path / "sample.py"
    path.write_text(
        "class Service:\n    def run(self):\n        unused = 1\n        return 2\n",
        encoding="utf-8",
    )
    findings = run_ruff(path, "sample.py")
    unused = next(item for item in findings if item.rule_id == "F841")
    assert unused.symbol == "Service.run"
    assert unused.path == "sample.py"
    assert unused.line == 3


def test_ruff_ignores_project_configuration(tmp_path):
    (tmp_path / "pyproject.toml").write_text('[tool.ruff.lint]\nignore = ["F"]\n', encoding="utf-8")
    path = tmp_path / "sample.py"
    path.write_text("import os\n", encoding="utf-8")
    assert "F401" in {item.rule_id for item in run_ruff(path)}


def test_bandit_flags_shell_injection(tmp_path):
    path = tmp_path / "sample.py"
    path.write_text(
        "import subprocess\n\n\ndef launch(cmd):\n    subprocess.call(cmd, shell=True)\n",
        encoding="utf-8",
    )
    findings = run_bandit(path)
    assert any(item.rule_id == "B602" and item.symbol == "launch" for item in findings)


def test_radon_flags_only_complex_functions(tmp_path):
    branches = "\n".join(f"    if value == {index}:\n        return {index}" for index in range(12))
    path = tmp_path / "sample.py"
    path.write_text(
        f"def complex_one(value):\n{branches}\n\n\ndef simple():\n    return 1\n", encoding="utf-8"
    )
    findings = run_radon(path)
    assert [item.symbol for item in findings] == ["complex_one"]


def test_symbol_lookup_prefers_innermost_function():
    source = "def outer():\n    def inner():\n        return 1\n    return inner\n"
    assert locate_symbol(source, 3) == "outer.<locals>.inner"
    assert locate_symbol(source, 4) == "outer"
    assert locate_symbol(source, 1) == "outer"
    assert locate_symbol("x = 1\n", 1) == "<module>"


@pytest.mark.skipif(
    shutil.which("node") is None or not ESLINT_ENTRY.exists(), reason="ESLint is not installed"
)
def test_eslint_analyses_files_outside_its_install_directory(tmp_path):
    path = tmp_path / "sample.js"
    path.write_text(
        "var limit = 1;\nexport function check(value) {\n  return value == limit;\n}\n",
        encoding="utf-8",
    )
    findings = run_eslint(path, "sample.js")
    rules = {item.rule_id: item for item in findings}
    assert "no-var" in rules
    assert rules["eqeqeq"].symbol == "check"
    assert rules["eqeqeq"].path == "sample.js"


def test_javascript_function_extraction_names_arrow_functions():
    source = "const add = (a, b) => a + b;\nfunction sub(a, b) { return a - b; }\n"
    assert {item.name for item in extract_functions(source)} == {"add", "sub"}
    assert has_syntax_error("function ( {") is True
    assert has_syntax_error(source) is False
