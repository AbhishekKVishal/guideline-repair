"""The static-checker rounds, signature changes and caller updates."""

import shutil

import pytest

from hybrid_repair.analysis.code_units import JAVASCRIPT, PYTHON
from hybrid_repair.analysis.signatures import (
    callers_need_update,
    calls_affected,
    convention_renames,
    signature_changes,
)
from hybrid_repair.analysis.static_checker import ESLINT_ENTRY, check_source
from hybrid_repair.domain import LINTER_SOURCE, Issue
from hybrid_repair.repair.file_fixer import fix_source
from hybrid_repair.repair.file_validation import caller_rejection_reasons, rejection_reasons
from hybrid_repair.repair.project_fixer import RunOptions, fix_project

LIB = """\
function price(base, tax, discount) {
  return base + tax - discount;
}

module.exports = { price };
"""
LIB_FIXED = """\
function price({ base, tax, discount }) {
  return base + tax - discount;
}

module.exports = { price };
"""
CALLER_TEST = """\
const assert = require('node:assert');
const lib = require('../lib');

assert.equal(lib.price(10, 2, 1), 11);
assert.equal(lib.price(5, 0, 0), 5);
"""
CALLER_TEST_UPDATED = """\
const assert = require('node:assert');
const lib = require('../lib');

assert.equal(lib.price({ base: 10, tax: 2, discount: 1 }), 11);
assert.equal(lib.price({ base: 5, tax: 0, discount: 0 }), 5);
"""


def _js(code: str) -> str:
    return f"```javascript\n{code}```"


def test_python_parameter_rename_only_matters_to_keyword_callers():
    before = "class Catalog:\n    def search(self, text, maxPrice=None):\n        return text\n"
    after = before.replace("maxPrice", "max_price")
    [change] = signature_changes(before, after, PYTHON)
    assert change.name == "Catalog.search" and change.renamed == {"maxPrice": "max_price"}
    assert callers_need_update(change, PYTHON)
    assert not calls_affected("catalog.search('lamp', 100)\n", PYTHON, change)
    assert calls_affected("catalog.search('lamp', maxPrice=100)\n", PYTHON, change)


def test_javascript_restructured_parameters_need_every_caller():
    [change] = signature_changes(LIB, LIB_FIXED, JAVASCRIPT)
    assert change.old_parameters == ("base", "tax", "discount")
    assert callers_need_update(change, JAVASCRIPT)
    assert calls_affected(CALLER_TEST, JAVASCRIPT, change)
    renamed = signature_changes(LIB, LIB.replace("tax", "taxAmount"), JAVASCRIPT)[0]
    assert not callers_need_update(renamed, JAVASCRIPT)


def test_rewrite_may_not_keep_old_parameters_behind_a_rest_parameter():
    assert rejection_reasons(LIB, LIB_FIXED, JAVASCRIPT) == []
    shim = LIB.replace("price(base, tax, discount)", "price(base, options = {}, ...rest)")
    [reason] = rejection_reasons(LIB, shim, JAVASCRIPT)
    assert "...rest" in reason
    python = "def total(a, b, c):\n    return a + b + c\n"
    assert "*args" in rejection_reasons(python, python.replace("a, b, c", "a, *args"), PYTHON)[0]


def test_caller_update_may_change_only_calls_and_keep_assertions():
    assert caller_rejection_reasons(CALLER_TEST, CALLER_TEST_UPDATED, JAVASCRIPT, ["price"]) == []
    dropped = CALLER_TEST_UPDATED.replace(
        "assert.equal(lib.price({ base: 5, tax: 0, discount: 0 }), 5);\n", ""
    )
    assert "assertions" in caller_rejection_reasons(CALLER_TEST, dropped, JAVASCRIPT, ["price"])[0]
    unrelated = CALLER_TEST_UPDATED.replace("node:assert", "assert")
    assert (
        "calls none of"
        in caller_rejection_reasons(CALLER_TEST, unrelated, JAVASCRIPT, ["price"])[0]
    )


def _checker_reporting(findings_by_source: dict[str, list[Issue]]):
    def checker(source: str, _name: str, _language: str) -> list[Issue]:
        return list(findings_by_source.get(source, []))

    return checker


def _lint(rule: str, line: int) -> Issue:
    return Issue(rule_id=rule, message="checker says so", source=LINTER_SOURCE, line=line)


def test_checker_findings_on_the_rewrite_get_another_round(scripted_llm):
    original = "function f(a) {\n  var x = a;\n  return x;\n}\n"
    first = "function f(a) {\n  let x = a;\n  return x;\n}\n"
    second = "function f(a) {\n  return a;\n}\n"
    checker = _checker_reporting(
        {original: [_lint("eslint:no-var", 2)], first: [_lint("eslint:prefer-const", 2)]}
    )
    answers = iter([_js(first), _js(second)])
    llm = scripted_llm(fix=lambda _source, _prompt: next(answers))
    outcome = fix_source(original, "f.js", JAVASCRIPT, None, llm, checker=checker, max_rounds=3)
    assert outcome.result.status == "fixed" and outcome.fixed_source == second
    assert outcome.result.rounds == [1, 0] and outcome.result.remaining_issues == []
    first_fix, follow_up = llm.calls[1], llm.calls[2]
    assert "[eslint:no-var]" in first_fix["prompt"] and first_fix["file"].content == original
    assert "[eslint:prefer-const]" in follow_up["prompt"]
    assert follow_up["file"].content == first  # the LLM's own rewrite goes back to it


def test_rounds_stop_when_the_checker_count_does_not_fall(scripted_llm):
    original = "function f(a) {\n  var x = a;\n  return x;\n}\n"
    first = "function f(a) {\n  let x = a;\n  return x;\n}\n"
    worse = "function f(a) {\n  let x = a; let y = 1;\n  return x;\n}\n"
    checker = _checker_reporting(
        {
            original: [_lint("eslint:no-var", 2)],
            first: [_lint("eslint:prefer-const", 2)],
            worse: [_lint("eslint:prefer-const", 2), _lint("eslint:no-unused-vars", 2)],
        }
    )
    answers = iter([_js(first), _js(worse)])
    llm = scripted_llm(fix=lambda _source, _prompt: next(answers))
    outcome = fix_source(original, "f.js", JAVASCRIPT, None, llm, checker=checker, max_rounds=3)
    assert outcome.fixed_source == first and outcome.result.rounds == [1, 2]
    assert [issue.rule_id for issue in outcome.result.remaining_issues] == ["eslint:prefer-const"]


def _caller_project(tmp_path):
    project = tmp_path / "project"
    (project / "tests").mkdir(parents=True)
    (project / "lib.js").write_text(LIB, encoding="utf-8")
    (project / "tests" / "lib.test.js").write_text(CALLER_TEST, encoding="utf-8")
    options = RunOptions(
        languages={".js": JAVASCRIPT}, excluded_directories=["tests"], test_directories=["tests"]
    )

    def review(_source: str) -> str:
        return '{"issues": [{"line": 1, "rule": "eslint:max-params", "message": "too many"}]}'

    return project, options, review


def test_changed_signature_updates_callers_in_test_files(tmp_path, scripted_llm):
    project, options, review = _caller_project(tmp_path)

    def answer(source: str, prompt: str) -> str:
        return (
            _js(CALLER_TEST_UPDATED) if "parameters or names changed" in prompt else _js(LIB_FIXED)
        )

    run = fix_project(
        project,
        None,
        scripted_llm(review=review, fix=answer),
        options,
        tmp_path / "r",
        progress=lambda _m: None,
    )
    [result] = run.files
    assert result.status == "fixed" and result.caller_updates == ["tests/lib.test.js"]
    assert result.signature_changes == [
        "price(base, tax, discount) -> price({ base, tax, discount })"
    ]
    assert (project / "tests" / "lib.test.js").read_text(encoding="utf-8") == CALLER_TEST_UPDATED
    assert (tmp_path / "r" / "originals" / "tests" / "lib.test.js").read_text(
        encoding="utf-8"
    ) == CALLER_TEST


def test_fix_is_undone_when_a_caller_cannot_be_updated(tmp_path, scripted_llm):
    project, options, review = _caller_project(tmp_path)
    no_assertions = (
        "const lib = require('../lib');\nlib.price({ base: 10, tax: 2, discount: 1 });\n"
    )

    def answer(source: str, prompt: str) -> str:
        return _js(no_assertions) if "parameters or names changed" in prompt else _js(LIB_FIXED)

    run = fix_project(
        project,
        None,
        scripted_llm(review=review, fix=answer),
        options,
        tmp_path / "r",
        progress=lambda _m: None,
    )
    assert run.files[0].status == "reverted"
    assert (project / "lib.js").read_text(encoding="utf-8") == LIB
    assert (project / "tests" / "lib.test.js").read_text(encoding="utf-8") == CALLER_TEST


@pytest.mark.skipif(
    shutil.which("node") is None or not ESLINT_ENTRY.exists(),
    reason="the repair checker's ESLint is not installed",
)
def test_eslint_checker_reports_rules_sonarjs_reuses():
    source = (
        "function f(a, b) {\n  if (a) {\n    return 1;\n  } else {\n    if (b) {\n"
        "      return 2;\n    }\n  }\n  return 3;\n}\nmodule.exports = { f };\n"
    )
    rules = {issue.rule_id for issue in check_source(source, "f.js", JAVASCRIPT)}
    assert "eslint:no-lonely-if" in rules


def test_python_checker_reports_naming_from_ruff_and_the_rule_checks():
    source = "def search(text, maxPrice=None):\n    return text, maxPrice\n"
    issues = check_source(source, "a.py", PYTHON)
    assert [(issue.rule_id, issue.line) for issue in issues] == [
        ("python:S117", 1),
        ("ruff:N803", 1),
    ]


def test_python_checker_reports_security_and_sonar_only_rules():
    source = (
        "import hashlib\nimport random\n\n"
        'DB_PASSWORD = "secret-value"\n\n\n'
        "def token():\n"
        "    return ''.join(random.choice('ab') for _ in range(8))\n\n\n"
        "def digest(text):\n"
        "    return hashlib.md5(text.encode()).hexdigest()\n\n\n"
        "def hash_password(password):\n"
        '    return hashlib.pbkdf2_hmac("sha256", password.encode(), b"salt", 1000)\n\n\n'
        "def kind(minutes):\n"
        '    return "short" if minutes < 30 else "long" if minutes < 60 else "very long"\n\n\n'
        "def lines():\n"
        "    out = []\n    out.append(1)\n    out.append(2)\n    out.append(3)\n    return out\n"
    )
    found = {(issue.rule_id, issue.line) for issue in check_source(source, "a.py", PYTHON)}
    assert {
        ("ruff:S105", 4),
        ("ruff:S311", 8),
        ("ruff:S324", 12),
        ("python:S2053", 16),
        ("python:S3358", 20),
        ("python:S9409", 25),
    } <= found
    assert not any(rule == "python:S9409" and line != 25 for rule, line in found)


def test_rest_parameter_that_replaces_no_parameters_is_accepted():
    original = (
        "function summarise() {\n  return Array.from(arguments).join(' ');\n}\n"
        "module.exports = { summarise };\n"
    )
    fixed = original.replace("summarise() {", "summarise(...parts) {").replace(
        "Array.from(arguments)", "parts"
    )
    assert rejection_reasons(original, fixed, JAVASCRIPT) == []


PERSON = """\
class Person:
    def __init__(self, firstName):
        self.firstName = firstName

    def fullName(self):
        return self.firstName.title()
"""
PERSON_FIXED = """\
class Person:
    def __init__(self, first_name):
        self.first_name = first_name

    def full_name(self):
        return self.first_name.title()
"""
PERSON_TEST = """\
from person import Person


def test_name():
    assert Person("ada").fullName() == "Ada"
    assert Person("bo").firstName == "bo"
"""
PERSON_TEST_UPDATED = PERSON_TEST.replace("fullName", "full_name").replace(
    "firstName", "first_name"
)


def test_convention_renames_of_methods_and_attributes():
    renames = convention_renames(PERSON, PERSON_FIXED, PYTHON)
    assert [(item.old, item.new, item.kind) for item in renames] == [
        ("Person.fullName", "Person.full_name", "definition"),
        ("Person.firstName", "Person.first_name", "attribute"),
    ]
    assert renames[0].affects(PERSON_TEST, PYTHON) and renames[1].affects(PERSON_TEST, PYTHON)
    assert rejection_reasons(PERSON, PERSON_FIXED, PYTHON)  # renames not allowed by default
    assert rejection_reasons(PERSON, PERSON_FIXED, PYTHON, allow_renames=True) == []
    unrelated = PERSON_FIXED.replace("full_name", "display")
    assert rejection_reasons(PERSON, unrelated, PYTHON, allow_renames=True)


def test_convention_rename_updates_uses_in_test_files(tmp_path, scripted_llm):
    project = tmp_path / "project"
    (project / "tests").mkdir(parents=True)
    (project / "person.py").write_text(PERSON, encoding="utf-8")
    (project / "tests" / "test_person.py").write_text(PERSON_TEST, encoding="utf-8")
    options = RunOptions(
        languages={".py": PYTHON}, excluded_directories=["tests"], test_directories=["tests"]
    )

    def review(_source: str) -> str:
        return '{"issues": [{"line": 5, "rule": "python:S100", "message": "camelCase"}]}'

    def answer(source: str, prompt: str) -> str:
        updated = PERSON_TEST_UPDATED if "parameters or names changed" in prompt else PERSON_FIXED
        return f"```python\n{updated}```"

    llm = scripted_llm(review=review, fix=answer)
    run = fix_project(project, None, llm, options, tmp_path / "r", progress=lambda _m: None)
    [result] = run.files
    assert result.status == "fixed" and result.caller_updates == ["tests/test_person.py"]
    assert "Person.fullName renamed to Person.full_name" in result.signature_changes
    assert "the attribute Person.firstName renamed to Person.first_name" in (
        result.signature_changes
    )
    test_file = project / "tests" / "test_person.py"
    assert test_file.read_text(encoding="utf-8") == PERSON_TEST_UPDATED
    assert "may be renamed" in next(
        call["prompt"] for call in llm.calls if "Fix the guideline" in call["prompt"]
    )


@pytest.mark.skipif(
    shutil.which("node") is None or not ESLINT_ENTRY.exists(),
    reason="the repair checker's ESLint is not installed",
)
def test_eslint_checker_reports_unicorn_rules_from_the_sonar_profile():
    source = "function f(text) {\n  return parseInt(text, 10);\n}\nmodule.exports = { f };\n"
    rules = {issue.rule_id for issue in check_source(source, "f.js", JAVASCRIPT)}
    assert "eslint:unicorn/prefer-number-properties" in rules
