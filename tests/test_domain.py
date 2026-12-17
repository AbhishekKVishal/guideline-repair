from guideline_repair.domain import Finding, compare_findings


def _finding(rule: str, line: int, symbol: str = "f") -> Finding:
    return Finding("ruff", rule, "message", "a.py", line, symbol=symbol)


def test_line_shift_is_not_reported_as_fix_plus_new_finding():
    delta = compare_findings([_finding("E501", 10)], [_finding("E501", 42)])
    assert not delta.fixed and not delta.introduced
    assert [item.line for item in delta.remaining] == [42]


def test_fixed_and_introduced_are_separated():
    delta = compare_findings([_finding("E501", 1)], [_finding("F841", 2)])
    assert [item.rule_id for item in delta.fixed] == ["E501"]
    assert [item.rule_id for item in delta.introduced] == ["F841"]
    assert not delta.remaining


def test_duplicate_findings_compare_as_a_multiset():
    delta = compare_findings(
        [_finding("E501", 1), _finding("E501", 2), _finding("E501", 3)], [_finding("E501", 9)]
    )
    assert len(delta.fixed) == 2
    assert len(delta.remaining) == 1


def test_same_rule_in_another_function_is_a_new_finding():
    delta = compare_findings([_finding("E501", 1, "f")], [_finding("E501", 1, "g")])
    assert len(delta.fixed) == 1
    assert len(delta.introduced) == 1
