import ast
import textwrap

from guideline_repair.features.identifier_tokens import (
    expand_abbreviations,
    identifier_document,
    split_identifier,
)
from guideline_repair.features.python_function_features import (
    cognitive_complexity,
    extract_comments,
    features_for_source,
)


def _complexity(source: str) -> int:
    return cognitive_complexity(ast.parse(textwrap.dedent(source)).body[0])


def test_identifier_splitting_handles_camel_snake_and_acronyms():
    assert split_identifier("parseHTTPResponse_v2") == ["parse", "http", "response", "v2"]
    assert split_identifier("trace_ctx") == ["trace", "ctx"]
    assert split_identifier("_private") == ["private"]


def test_abbreviations_are_expanded():
    assert expand_abbreviations(["trace", "ctx"]) == ["trace", "context"]
    assert identifier_document(["dataFrame", "trace_ctx"]) == "data frame trace context"


def test_cognitive_complexity_matches_campbell_worked_rules():
    # if (+1), nested for (+2), nested if (+3).
    nested = """
    def f(items):
        if items:
            for item in items:
                if item:
                    return item
    """
    assert _complexity(nested) == 6

    # if (+1), elif (+1), else (+1): flat, with no nesting penalty for the branches.
    chain = """
    def f(value):
        if value == 1:
            return 1
        elif value == 2:
            return 2
        else:
            return 3
    """
    assert _complexity(chain) == 3

    # One sequence of boolean operators costs 1, on top of the if.
    boolean = """
    def f(a, b, c):
        if a and b and c:
            return True
        return False
    """
    assert _complexity(boolean) == 2


def test_features_for_the_proposal_example():
    source = textwrap.dedent(
        """
        def process(self, dataFrame, trace_ctx):  # naming
            if dataFrame is not None:
                if len(dataFrame) > 0:
                    return dataFrame
        """
    )
    features = features_for_source(source, is_method=True)
    assert features["parameter_count"] == 3
    assert features["max_nesting_depth"] == 2
    assert features["is_method"] == 1
    assert "context" in features["identifier_text"]
    assert features["comment_text"] == "naming"


def test_comment_extraction_survives_broken_code():
    assert extract_comments("x = (1,  # note\n") == ["note"]
    assert features_for_source("def broken(:\n") is None
