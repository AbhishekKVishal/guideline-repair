import textwrap

import pytest

from hybrid_repair.analysis.python_rule_checks import CHECKED_RULES, check_source


def rules_in(source: str) -> set[str]:
    return {finding.rule for finding in check_source(textwrap.dedent(source))}


@pytest.mark.parametrize(
    ("rule", "violating", "compliant"),
    [
        (
            "python:S117",
            "def total(items):\n    runningTotal = 0\n    for item in items:\n"
            "        runningTotal += item\n    return runningTotal\n",
            "def total(items):\n    running_total = 0\n    for item in items:\n"
            "        running_total += item\n    return running_total\n",
        ),
        (
            "python:S1481",
            "def area(width, height):\n    unused = width * 2\n    return width * height\n",
            "def area(width, height):\n    return width * height\n",
        ),
        (
            "python:S1172",
            "def area(width, height, depth):\n    return width * height\n",
            "def area(width, height):\n    return width * height\n",
        ),
        (
            "python:S1066",
            "def check(a, b):\n    if a:\n        if b:\n            return 1\n    return 0\n",
            "def check(a, b):\n    if a and b:\n        return 1\n    return 0\n",
        ),
        (
            "python:S112",
            "def load(path):\n    if not path:\n        raise Exception('no path')\n"
            "    return path\n",
            "def load(path):\n    if not path:\n        raise ValueError('no path')\n"
            "    return path\n",
        ),
        (
            "python:S5754",
            "def run(task):\n    try:\n        task()\n    except:\n        return False\n"
            "    return True\n",
            "def run(task):\n    try:\n        task()\n    except ValueError:\n"
            "        return False\n    return True\n",
        ),
        (
            "python:S1940",
            "def missing(key, seen):\n    return not key in seen\n",
            "def missing(key, seen):\n    return key not in seen\n",
        ),
        (
            "python:S1135",
            "def rate():\n    # TODO: read from config\n    return 3\n",
            "def rate():\n    # Read from config later.\n    return 3\n",
        ),
        (
            "python:S1244",
            "def is_zero(value):\n    return value == 0.0\n",
            "def is_zero(value):\n    return abs(value) < 1e-9\n",
        ),
        (
            "python:S5806",
            "def names(rows):\n    list = [row.name for row in rows]\n    return list\n",
            "def names(rows):\n    found = [row.name for row in rows]\n    return found\n",
        ),
        (
            "python:S1763",
            "def first(items):\n    return items[0]\n    print('done')\n",
            "def first(items):\n    return items[0]\n",
        ),
        (
            "python:S3626",
            "def log(message):\n    print(message)\n    return\n",
            "def log(message):\n    print(message)\n",
        ),
        (
            "python:S1542",
            "def loadConfig(path):\n    return open(path).read()\n",
            "def load_config(path):\n    return open(path).read()\n",
        ),
        (
            "python:S100",
            "class Store:\n    def getItem(self, key):\n        return key\n",
            "class Store:\n    def get_item(self, key):\n        return key\n",
        ),
        (
            "python:S116",
            "class Store:\n    def __init__(self):\n        self.itemCount = 0\n",
            "class Store:\n    def __init__(self):\n        self.item_count = 0\n",
        ),
        (
            "python:S5799",
            "def greeting():\n    return 'hello' 'world'\n",
            "def greeting():\n    return 'hello world'\n",
        ),
        (
            "python:S1192",
            "def labels():\n    a = 'pending review'\n    b = 'pending review'\n"
            "    c = 'pending review'\n    return a, b, c\n",
            "PENDING = 'pending review'\n\ndef labels():\n    return PENDING, PENDING, PENDING\n",
        ),
        (
            "python:S1226",
            "def scale(value, factor):\n    factor = 2\n    return value * factor\n",
            "def scale(value, factor):\n    return value * factor\n",
        ),
    ],
)
def test_each_check_flags_the_violation_and_not_the_fix(rule, violating, compliant):
    assert rule in CHECKED_RULES
    assert rule in rules_in(violating)
    assert rule not in rules_in(compliant)


def test_cognitive_complexity_counts_nesting():
    deep = """
    def route(a, b, c, d):
        for x in a:
            if x:
                for y in b:
                    if y and c:
                        while d:
                            if x > y:
                                return 1
                            elif x < y:
                                return 2
                            else:
                                return 3
        return 0
    """
    flat = "def route(a):\n    if a:\n        return 1\n    return 0\n"
    assert "python:S3776" in rules_in(deep)
    assert "python:S3776" not in rules_in(flat)


def test_merging_is_not_asked_for_when_a_condition_is_an_or():
    source = "def f(a, b, c):\n    if a:\n        if b or c:\n            return 1\n    return 0\n"
    assert "python:S1066" not in rules_in(source)


def test_empty_except_is_not_an_empty_block_but_empty_if_is():
    except_pass = "def f(g):\n    try:\n        g()\n    except KeyError:\n        pass\n"
    if_pass = "def f(a):\n    if a:\n        pass\n    return a\n"
    assert "python:S108" not in rules_in(except_pass)
    assert "python:S108" in rules_in(if_pass)


def test_methods_of_subclasses_may_keep_unused_parameters():
    source = "class Handler(Base):\n    def handle(self, request, extra):\n        return request\n"
    assert "python:S1172" not in rules_in(source)


def test_commented_out_code_is_found_but_prose_is_not():
    code = "def f(items):\n    # items.sort(key=len)\n    return items\n"
    prose = "def f(items):\n    # Note: sorted by the caller.\n    return items\n"
    assert "python:S125" in rules_in(code)
    assert "python:S125" not in rules_in(prose)


def test_unparsable_source_has_no_findings():
    assert check_source("def broken(:\n") == []
