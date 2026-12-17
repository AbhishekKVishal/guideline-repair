from hybrid_repair.analysis.code_units import (
    JAVASCRIPT,
    PYTHON,
    defined_names,
    extract_units,
    is_valid_syntax,
)
from hybrid_repair.detection.code_text import code_tokens, identifier_style, structural_features

PYTHON_SOURCE = """\
class Basket:
    def total(self, items):
        lineTotal = 0
        for item in items:
            lineTotal += item
        return lineTotal


def helper(value):
    def inner():
        return value
    return inner()
"""

JAVASCRIPT_SOURCE = """\
function outer(a) {
  const inner = function () {
    return a;
  };
  return inner();
}
class Shop {
  open(day) {
    return day;
  }
}
"""


def test_python_units_cover_methods_and_nested_functions():
    units = extract_units(PYTHON_SOURCE, PYTHON, min_lines=1)
    assert [unit.name for unit in units] == ["Basket.total", "helper", "helper.<locals>.inner"]
    assert units[0].start_line == 2 and units[0].end_line == 6
    assert units[0].source.lstrip().startswith("def total")


def test_interface_names_ignore_local_helpers():
    assert defined_names(PYTHON_SOURCE, PYTHON) == {"Basket", "Basket.total", "helper"}
    assert defined_names(JAVASCRIPT_SOURCE, JAVASCRIPT) == {"outer", "open"}


def test_syntax_checks_both_languages():
    assert is_valid_syntax(PYTHON_SOURCE, PYTHON)
    assert not is_valid_syntax("def broken(:\n", PYTHON)
    assert is_valid_syntax(JAVASCRIPT_SOURCE, JAVASCRIPT)
    assert not is_valid_syntax("function (", JAVASCRIPT)


def test_identifier_styles():
    assert identifier_style("lineTotal") == "camel"
    assert identifier_style("line_total") == "lower_snake"
    assert identifier_style("LineTotal") == "pascal"
    assert identifier_style("MAX_SIZE") == "upper_snake"
    assert identifier_style("Line_Total") == "mixed_underscore"


def test_tokens_mark_comments_strings_and_naming_style():
    tokens = code_tokens('x = "a"  # TODO: x = compute()\nlineTotal = 1\n', PYTHON).split()
    assert {"tok_comment", "tok_comment_todo", "tok_comment_code", "tok_string"} <= set(tokens)
    assert "style_camel" in tokens and "line" in tokens and "total" in tokens


def test_structural_features_count_repetition_and_nesting():
    source = (
        "def f(a, b, c):\n"
        "    if a:\n"
        "        if b:\n"
        '            return "same text"\n'
        '    log("same text")\n'
        '    return "same text"\n'
    )
    features = structural_features(source, PYTHON)
    assert features["parameters"] == 3
    assert features["max_string_repeat"] == 3
    assert features["max_depth"] == 3
    assert features["branches"] == 2
