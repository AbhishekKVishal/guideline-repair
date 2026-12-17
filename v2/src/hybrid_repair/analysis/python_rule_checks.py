"""Deterministic checks for the SonarQube Python rules the detector learns.

Why they exist: the dataset's labels are incomplete. A function counts as compliant whenever
the dataset recorded no issue in it, but rules were not enabled for every project or every
release (``python:S1226`` has 18 positives in the training projects and 184 in the two test
projects), so many "compliant" functions do break the rule. These checks apply each rule the
same way to every file, which turns those silent misses into labels.

Each check follows the SonarQube rule's description and default parameters as closely as a
single-file static check can. They are approximations of SonarQube, not SonarQube itself,
so the corpus builder measures how well each one agrees with the dataset and only uses the
ones that agree (see ``hybrid_repair.data.label_cleaning``). SonarQube itself is kept out of
labelling: it is the evaluator, and the model must not be trained to imitate it directly.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
import warnings
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

LOCAL_NAME = re.compile(r"^[_a-z][a-z0-9_]*$")  # S117 default format
FUNCTION_NAME = re.compile(r"^[a-z_][a-z0-9_]*$")  # S1542 and S100 default format
FIELD_NAME = re.compile(r"^[_a-z][_a-z0-9]*$")  # S116 default format
MAX_PARAMETERS = 13  # S107 default
MAX_COGNITIVE_COMPLEXITY = 15  # S3776 default
DUPLICATION_THRESHOLD = 3  # S1192 default
# S1192: calibrated line by line on the training projects' recorded issues (recall 0.96,
# precision 0.76); SonarQube's documented minimum is 5, but 6 matches its findings better.
MIN_DUPLICATED_LENGTH = 6
MIN_IDENTICAL_BODY_LINES = 3  # S4144 ignores very short functions
TODO = re.compile(r"\bTODO\b", re.IGNORECASE)
FIXME = re.compile(r"\bFIXME\b", re.IGNORECASE)
TOOL_DIRECTIVE = re.compile(
    r"^\s*(type:|noqa|pylint:|pragma|fmt:|isort:|mypy:|pyright:|nosec|-\*-|!)", re.IGNORECASE
)

BUILTIN_NAMES = frozenset(
    """abs aiter all anext any ascii bin bool breakpoint bytearray bytes callable chr
    classmethod compile complex delattr dict dir divmod enumerate eval exec filter float
    format frozenset getattr globals hasattr hash help hex id input int isinstance issubclass
    iter len list locals map max memoryview min next object oct open ord pow print property
    range repr reversed round set setattr slice sorted staticmethod str sum super tuple type
    vars zip""".split()
)

# What each check flags, in one line. Used in documentation and in the synthetic-data prompt,
# so the generator writes code the checker will recognise.
CHECK_DESCRIPTIONS = {
    "python:S100": "a method whose name does not match ^[a-z_][a-z0-9_]*$ (e.g. camelCase), "
    "in a class without a base class",
    "python:S1066": "an `if` with no `else` whose whole body is another `if` with no `else`, "
    "neither condition being an `or`",
    "python:S107": f"a function with more than {MAX_PARAMETERS} parameters (self/cls excluded)",
    "python:S108": "a nested block (if/else/for/while/with/try/finally, not except) containing "
    "only `pass` and no comment",
    "python:S112": "`raise Exception(...)` or `raise BaseException(...)`",
    "python:S1134": "a comment containing FIXME",
    "python:S1135": "a comment containing TODO",
    "python:S1143": "`return`, or a `break`/`continue` leaving the block, inside `finally`",
    "python:S116": "an instance attribute `self.x = ...` whose name does not match "
    "^[_a-z][_a-z0-9]*$",
    "python:S117": "a local variable or parameter whose name does not match ^[_a-z][a-z0-9_]*$",
    "python:S1172": "a function or method parameter (including *args/**kwargs) never used in "
    "the body; not self, not in special or overriding methods, callbacks or test functions",
    "python:S1186": "a function whose body is only `pass`, with no comment",
    "python:S1192": f"the same string literal of {MIN_DUPLICATED_LENGTH}+ characters, not a "
    f"single identifier-like word, written {DUPLICATION_THRESHOLD} or more times in a file",
    "python:S1226": "a parameter overwritten by an assignment before it is ever read",
    "python:S1244": "`==` or `!=` comparison with a float literal",
    "python:S125": "a comment that is commented-out Python code",
    "python:S1481": "a local variable never read: assigned, unpacked, a loop or comprehension "
    "variable, or an `except ... as` name",
    "python:S1542": "a module-level function whose name does not match ^[a-z_][a-z0-9_]*$",
    "python:S1763": "a statement after `return`, `raise`, `break` or `continue` in the same block",
    "python:S1940": "`not a == b`, `not x in y` and similar: `not` applied to one comparison",
    "python:S3626": "a bare `return` as the last statement of a function, or `continue` as the "
    "last statement of a loop",
    "python:S3776": f"a function with cognitive complexity above {MAX_COGNITIVE_COMPLEXITY}",
    "python:S4144": "two functions in the same class or module with identical bodies",
    "python:S5603": "a nested function or class defined inside a function and never used",
    "python:S5754": "a bare `except:` or `except BaseException:` that does not re-raise",
    "python:S5799": "two string literals side by side on one line (implicit concatenation)",
    "python:S5806": "a local variable named like a builtin (list, id, type, ...)",
    "python:S905": "an expression statement with no effect, such as `x == 1` or `a + b` alone",
}
CHECKED_RULES = frozenset(CHECK_DESCRIPTIONS)

_FUNCTIONS = ast.FunctionDef | ast.AsyncFunctionDef
_SCOPES = ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef
_LOOPS = ast.For | ast.AsyncFor | ast.While
_JUMPS = ast.Return | ast.Raise | ast.Break | ast.Continue
_INVERTIBLE_COMPARISONS = (
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.In,
    ast.NotIn,
    ast.Is,
    ast.IsNot,
)
_NO_EFFECT = (
    ast.Name,
    ast.Compare,
    ast.BinOp,
    ast.UnaryOp,
    ast.List,
    ast.Tuple,
    ast.Set,
    ast.Dict,
)


@dataclass(frozen=True, order=True)
class Finding:
    line: int
    rule: str


def parse_quietly(source: str) -> ast.Module | None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            return ast.parse(source)
    except (SyntaxError, ValueError):
        return None


def check_source(source: str) -> list[Finding]:
    """Every finding in a Python file; empty if the file does not parse."""
    tree = parse_quietly(source)
    if tree is None:
        return []
    return sorted(_FileChecker(source, tree).run())


# --- helpers -------------------------------------------------------------------------------


def _scope_walk(node: ast.AST) -> Iterator[ast.AST]:
    """Nodes in ``node``'s own scope: nested functions, lambdas and classes are yielded but
    not entered."""
    for child in ast.iter_child_nodes(node):
        yield child
        if not isinstance(child, _SCOPES):
            yield from _scope_walk(child)


def _walk_skipping_scopes(statements: list[ast.stmt]) -> Iterator[ast.AST]:
    for statement in statements:
        yield statement
        if not isinstance(statement, _SCOPES):
            yield from _scope_walk(statement)


def _bound_names(target: ast.AST, unpacked: bool = False) -> Iterator[tuple[ast.Name, bool]]:
    if isinstance(target, ast.Name):
        yield target, unpacked
    elif isinstance(target, ast.Tuple | ast.List):
        for element in target.elts:
            yield from _bound_names(element, True)
    elif isinstance(target, ast.Starred):
        yield from _bound_names(target.value, True)


def _names_read(node: ast.AST) -> set[str]:
    return {
        item.id
        for item in ast.walk(node)
        if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load | ast.Del)
    }


def _docstring_node(body: list[ast.stmt]) -> ast.AST | None:
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        if isinstance(body[0].value.value, str):
            return body[0].value
    return None


def _is_trivial_body(body: list[ast.stmt]) -> bool:
    """Only a docstring, ``pass``, ``...`` or a ``raise``: a stub or an interface."""
    statements = body[1:] if _docstring_node(body) else body
    return all(
        isinstance(item, ast.Pass | ast.Raise)
        or (isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant))
        for item in statements
    )


def _parameters(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.arg]:
    arguments = function.args
    return [
        *arguments.posonlyargs,
        *arguments.args,
        *([arguments.vararg] if arguments.vararg else []),
        *arguments.kwonlyargs,
        *([arguments.kwarg] if arguments.kwarg else []),
    ]


def _decorator_names(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    names = set()
    for decorator in function.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if isinstance(target, ast.Name):
            names.add(target.id)
        elif isinstance(target, ast.Attribute):
            names.add(target.attr)
    return names


def _exception_names(node: ast.AST | None) -> set[str]:
    if node is None:
        return set()
    if isinstance(node, ast.Tuple):
        return set().union(*(_exception_names(element) for element in node.elts))
    if isinstance(node, ast.Name):
        return {node.id}
    if isinstance(node, ast.Attribute):
        return {node.attr}
    return set()


# --- the checker ---------------------------------------------------------------------------


class _FileChecker:
    def __init__(self, source: str, tree: ast.Module) -> None:
        self.source = source
        self.tree = tree
        self.lines = source.splitlines()
        self.findings: set[Finding] = set()
        self.parents: dict[ast.AST, ast.AST] = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                self.parents[child] = node
        self.comment_lines: set[int] = set()
        # Names used as values rather than called, e.g. `callback=on_click`: such a function
        # must keep the signature its caller expects.
        called = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
        self.passed_as_value = {
            node.id if isinstance(node, ast.Name) else node.attr
            for node in ast.walk(tree)
            if isinstance(node, ast.Name | ast.Attribute)
            and isinstance(node.ctx, ast.Load)
            and id(node) not in called
        }

    def _may_override(self, function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        """A method of a class with a base class may be overriding an inherited method."""
        owner = self.parents.get(function)
        return isinstance(owner, ast.ClassDef) and any(
            not (isinstance(base, ast.Name) and base.id == "object") for base in owner.bases
        )

    def add(self, line: int, rule: str) -> None:
        self.findings.add(Finding(line, rule))

    def run(self) -> set[Finding]:
        self._check_tokens()
        for node in ast.walk(self.tree):
            if isinstance(node, _FUNCTIONS):
                self._check_function(node)
            elif isinstance(node, ast.If):
                self._check_mergeable_if(node)
            elif isinstance(node, ast.Raise):
                self._check_generic_raise(node)
            elif isinstance(node, ast.Try | getattr(ast, "TryStar", ast.Try)):
                self._check_finally_jumps(node)
            elif isinstance(node, ast.ExceptHandler):
                self._check_swallowed_exit(node)
            elif isinstance(node, ast.Compare):
                self._check_float_equality(node)
            elif isinstance(node, ast.UnaryOp):
                self._check_inverted_comparison(node)
            elif isinstance(node, ast.Expr):
                self._check_no_effect(node)
            self._check_blocks(node)
        self._check_duplicated_literals()
        self._check_identical_functions()
        return self.findings

    # tokens: comments and implicit concatenation

    def _check_tokens(self) -> None:
        try:
            tokens = list(tokenize.generate_tokens(io.StringIO(self.source).readline))
        except (tokenize.TokenError, SyntaxError, IndentationError):
            return
        fstring_start = getattr(tokenize, "FSTRING_START", None)
        fstring_end = getattr(tokenize, "FSTRING_END", None)
        comment_blocks: list[list[tuple[int, str]]] = []
        depth = 0
        previous_string_end: int | None = None
        for token in tokens:
            kind, text, (start_line, _), (end_line, _), line = token
            if kind == tokenize.COMMENT:
                self.comment_lines.add(start_line)
                body = text.lstrip("#").strip()
                if TODO.search(body):
                    self.add(start_line, "python:S1135")
                if FIXME.search(body):
                    self.add(start_line, "python:S1134")
                if line.strip().startswith("#"):
                    block = comment_blocks[-1] if comment_blocks else None
                    if block and block[-1][0] == start_line - 1:
                        block.append((start_line, body))
                    else:
                        comment_blocks.append([(start_line, body)])
                continue
            if kind in (tokenize.NL, tokenize.INDENT, tokenize.DEDENT):
                continue
            if fstring_start is not None and kind == fstring_start:
                if depth == 0:
                    self._string_starts(start_line, previous_string_end)
                depth += 1
                continue
            if fstring_end is not None and kind == fstring_end:
                depth -= 1
                if depth == 0:
                    previous_string_end = end_line
                continue
            if depth:
                continue
            if kind == tokenize.STRING:
                self._string_starts(start_line, previous_string_end)
                previous_string_end = end_line
            else:
                previous_string_end = None
        for block in comment_blocks:
            if _is_commented_code([body for _, body in block]):
                self.add(block[0][0], "python:S125")

    def _string_starts(self, line: int, previous_string_end: int | None) -> None:
        if previous_string_end == line:
            self.add(line, "python:S5799")

    # functions

    def _check_function(self, function: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        parent = self.parents.get(function)
        is_method = isinstance(parent, ast.ClassDef)
        decorators = _decorator_names(function)
        name_rule = "python:S100" if is_method else "python:S1542"
        # An overriding method (setUp, visit_Name, ...) cannot choose its own name.
        if not FUNCTION_NAME.match(function.name) and not self._may_override(function):
            self.add(function.lineno, name_rule)

        parameters = _parameters(function)
        implicit_first = is_method and "staticmethod" not in decorators and parameters
        explicit = parameters[1:] if implicit_first else parameters
        named = [
            item
            for item in explicit
            if item is not function.args.vararg and item is not function.args.kwarg
        ]
        if len(named) > MAX_PARAMETERS:
            self.add(function.lineno, "python:S107")
        for parameter in explicit:
            if not LOCAL_NAME.match(parameter.arg):
                self.add(parameter.lineno, "python:S117")

        self._check_unused_parameters(function, explicit, is_method)
        self._check_overwritten_parameters(function, explicit)
        self._check_locals(function)
        self._check_empty_function(function)
        self._check_redundant_return(function)
        if is_method and implicit_first:
            self._check_field_names(function, parameters[0].arg)
        if not isinstance(self.parents.get(function), _FUNCTIONS):
            if _cognitive_complexity(function, self.lines) > MAX_COGNITIVE_COMPLEXITY:
                self.add(function.lineno, "python:S3776")

    def _check_unused_parameters(
        self, function: ast.FunctionDef | ast.AsyncFunctionDef, parameters, is_method: bool
    ) -> None:
        if _is_trivial_body(function.body) or function.decorator_list:
            return
        # These must keep the signature their callers expect: overriding and special
        # methods, callbacks passed by name, and pytest tests (parameters are fixtures).
        if is_method and (function.name.startswith("__") or self._may_override(function)):
            return
        if function.name in self.passed_as_value or function.name.startswith("test"):
            return
        used = _names_read(function)
        for parameter in parameters:
            if not parameter.arg.startswith("_") and parameter.arg not in used:
                self.add(parameter.lineno, "python:S1172")

    def _check_overwritten_parameters(self, function, parameters) -> None:
        pending = {item.arg for item in parameters}
        for statement in function.body:
            if not pending:
                return
            read = _names_read(statement)
            if isinstance(statement, ast.Assign | ast.AnnAssign) and statement.value is not None:
                targets = (
                    statement.targets if isinstance(statement, ast.Assign) else [statement.target]
                )
                read_in_value = _names_read(statement.value)
                for target in targets:
                    if isinstance(target, ast.Name) and target.id in pending:
                        if target.id not in read_in_value:
                            self.add(statement.lineno, "python:S1226")
                        pending.discard(target.id)
            pending -= read
            if not isinstance(statement, ast.Assign | ast.AnnAssign | ast.Expr):
                # Past a branch or loop, later overwrites may be conditional; stop.
                return

    def _check_locals(self, function: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        declared_outside = {
            name
            for node in _walk_skipping_scopes(function.body)
            if isinstance(node, ast.Global | ast.Nonlocal)
            for name in node.names
        }
        read = _names_read(function)
        uses_frame = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"locals", "vars", "eval", "exec"}
            for node in ast.walk(function)
        )
        first_binding: dict[str, int] = {}
        # Bindings whose value must be read somewhere (S1481). SonarQube counts names in
        # tuple unpacking, loop and comprehension variables and `except ... as` names too.
        must_be_read: dict[str, int] = {}
        for node in _walk_skipping_scopes(function.body):
            targets: list[tuple[ast.AST, bool]] = []  # (target, its value must be read)
            if isinstance(node, ast.Assign):
                targets = [(target, True) for target in node.targets]
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets = [(node.target, True)]
            elif isinstance(node, ast.For | ast.AsyncFor):
                targets = [(node.target, True)]
            elif isinstance(node, ast.AugAssign | ast.NamedExpr):
                targets = [(node.target, False)]
            elif isinstance(node, ast.With | ast.AsyncWith):
                # An unused `as` name is common and harmless; only its naming is checked.
                targets = [(item.optional_vars, False) for item in node.items if item.optional_vars]
            elif isinstance(node, ast.comprehension):
                for name, _ in _bound_names(node.target):
                    must_be_read.setdefault(name.id, name.lineno)
            elif isinstance(node, ast.ExceptHandler) and node.name:
                must_be_read.setdefault(node.name, node.lineno)
            for target, value_read in targets:
                for name, _ in _bound_names(target):
                    if name.id in declared_outside:
                        continue
                    first_binding.setdefault(name.id, name.lineno)
                    if value_read:
                        must_be_read.setdefault(name.id, name.lineno)
            if isinstance(node, _FUNCTIONS | ast.ClassDef) and not node.decorator_list:
                if node.name not in read:
                    self.add(node.lineno, "python:S5603")

        for name, line in first_binding.items():
            if not LOCAL_NAME.match(name):
                self.add(line, "python:S117")
            if name in BUILTIN_NAMES:
                self.add(line, "python:S5806")
        if uses_frame:
            return
        for name, line in must_be_read.items():
            if name not in read and not name.startswith("_"):
                self.add(line, "python:S1481")

    def _check_empty_function(self, function) -> None:
        if len(function.body) == 1 and isinstance(function.body[0], ast.Pass):
            end = function.body[0].lineno
            if not any(line in self.comment_lines for line in range(function.lineno, end + 1)):
                self.add(function.lineno, "python:S1186")

    def _check_redundant_return(self, function) -> None:
        last = function.body[-1]
        if isinstance(last, ast.Return) and last.value is None and len(function.body) > 1:
            self.add(last.lineno, "python:S3626")

    def _check_field_names(self, function, receiver: str) -> None:
        for node in _walk_skipping_scopes(function.body):
            targets: list[ast.AST] = []
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, ast.AnnAssign | ast.AugAssign):
                targets = [node.target]
            for target in targets:
                for item in ast.walk(target):
                    if (
                        isinstance(item, ast.Attribute)
                        and isinstance(item.value, ast.Name)
                        and item.value.id == receiver
                        and isinstance(item.ctx, ast.Store)
                        and not FIELD_NAME.match(item.attr)
                    ):
                        self.add(item.lineno, "python:S116")

    # statements

    def _check_mergeable_if(self, node: ast.If) -> None:
        if node.orelse or len(node.body) != 1:
            return
        inner = node.body[0]
        if not isinstance(inner, ast.If) or inner.orelse:
            return
        # SonarQube does not ask to merge when either condition is an `or`: the merged
        # condition would need brackets.
        if any(
            isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or)
            for test in (node.test, inner.test)
        ):
            return
        self.add(inner.lineno, "python:S1066")

    def _check_generic_raise(self, node: ast.Raise) -> None:
        raised = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
        if isinstance(raised, ast.Name) and raised.id in {"Exception", "BaseException"}:
            self.add(node.lineno, "python:S112")

    def _check_finally_jumps(self, node: ast.Try) -> None:
        def visit(statements: list[ast.stmt], in_loop: bool) -> None:
            for statement in statements:
                if isinstance(statement, _SCOPES):
                    continue
                if isinstance(statement, ast.Return) or (
                    isinstance(statement, ast.Break | ast.Continue) and not in_loop
                ):
                    self.add(statement.lineno, "python:S1143")
                for field in ("body", "orelse", "finalbody"):
                    block = getattr(statement, field, None)
                    if isinstance(block, list):
                        visit(block, in_loop or isinstance(statement, _LOOPS))
                for handler in getattr(statement, "handlers", []):
                    visit(handler.body, in_loop)

        visit(node.finalbody, in_loop=False)

    def _check_swallowed_exit(self, handler: ast.ExceptHandler) -> None:
        caught = _exception_names(handler.type)
        if handler.type is not None and not caught & {"BaseException", "SystemExit"}:
            return
        if not any(isinstance(node, ast.Raise) for node in _walk_skipping_scopes(handler.body)):
            self.add(handler.lineno, "python:S5754")

    def _check_float_equality(self, node: ast.Compare) -> None:
        if not any(isinstance(op, ast.Eq | ast.NotEq) for op in node.ops):
            return
        for operand in (node.left, *node.comparators):
            if isinstance(operand, ast.UnaryOp) and isinstance(operand.op, ast.USub | ast.UAdd):
                operand = operand.operand
            if isinstance(operand, ast.Constant) and isinstance(operand.value, float):
                self.add(node.lineno, "python:S1244")
                return

    def _check_inverted_comparison(self, node: ast.UnaryOp) -> None:
        if isinstance(node.op, ast.Not) and isinstance(node.operand, ast.Compare):
            comparison = node.operand
            if len(comparison.ops) == 1 and isinstance(comparison.ops[0], _INVERTIBLE_COMPARISONS):
                self.add(node.lineno, "python:S1940")

    def _check_no_effect(self, node: ast.Expr) -> None:
        value = node.value
        if isinstance(value, ast.Constant):
            if value.value is not Ellipsis and not isinstance(value.value, str | bytes):
                self.add(node.lineno, "python:S905")
        elif isinstance(value, _NO_EFFECT):
            self.add(node.lineno, "python:S905")

    def _check_blocks(self, node: ast.AST) -> None:
        blocks: list[list[ast.stmt]] = []
        if isinstance(node, ast.If | ast.For | ast.AsyncFor | ast.While):
            blocks = [node.body, node.orelse]
        elif isinstance(node, ast.With | ast.AsyncWith | ast.ExceptHandler):
            blocks = [node.body]
        elif isinstance(node, ast.Try | getattr(ast, "TryStar", ast.Try)):
            blocks = [node.body, node.orelse, node.finalbody]
        elif isinstance(node, _FUNCTIONS | ast.Module | ast.ClassDef):
            blocks = [node.body]
        for block in blocks:
            for position, statement in enumerate(block[:-1]):
                if isinstance(statement, _JUMPS):
                    self.add(block[position + 1].lineno, "python:S1763")
                    break
            if isinstance(node, _LOOPS) and block is node.body and block:
                if isinstance(block[-1], ast.Continue) and len(block) > 1:
                    self.add(block[-1].lineno, "python:S3626")
            # `except ...: pass` is not S108: SonarQube leaves empty handlers to other rules.
            if (
                not isinstance(node, _FUNCTIONS | ast.Module | ast.ClassDef | ast.ExceptHandler)
                and len(block) == 1
                and isinstance(block[0], ast.Pass)
            ):
                line = block[0].lineno
                if line not in self.comment_lines and line - 1 not in self.comment_lines:
                    self.add(line, "python:S108")

    # whole file

    def _check_duplicated_literals(self) -> None:
        skipped = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Module | ast.ClassDef | _FUNCTIONS):
                docstring = _docstring_node(node.body)
                if docstring is not None:
                    skipped.add(docstring)
            elif isinstance(node, ast.JoinedStr):
                skipped.update(node.values)
        occurrences: dict[str | bytes, list[int]] = defaultdict(list)
        for node in ast.walk(self.tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str | bytes)
                and node not in skipped
                and len(node.value) >= MIN_DUPLICATED_LENGTH
                # Identifier-like literals ("index", "utf_8") are keys and names, not text;
                # on the training projects SonarQube flags almost none of them.
                and not (isinstance(node.value, str) and node.value.isidentifier())
            ):
                occurrences[node.value].append(node.lineno)
        for lines in occurrences.values():
            if len(lines) >= DUPLICATION_THRESHOLD:
                self.add(min(lines), "python:S1192")

    def _check_identical_functions(self) -> None:
        groups: dict[int, dict[str, ast.AST]] = defaultdict(dict)
        for node in ast.walk(self.tree):
            if not isinstance(node, _FUNCTIONS):
                continue
            body = node.body
            if (body[-1].end_lineno or body[-1].lineno) - body[0].lineno + 1 < (
                MIN_IDENTICAL_BODY_LINES
            ):
                continue
            # ast.dump leaves out positions, so equal dumps mean equal code.
            structure = "\n".join(ast.dump(statement) for statement in body)
            seen = groups[id(self.parents.get(node))]
            if structure in seen:
                self.add(node.lineno, "python:S4144")
            else:
                seen[structure] = node


def _is_commented_code(texts: list[str]) -> bool:
    """A block of full-line comments that is itself Python code, not prose."""
    lines = [text for text in texts if text and not TOOL_DIRECTIVE.match(text)]
    if not lines:
        return False
    tree = parse_quietly("\n".join(lines))
    if tree is None:
        # Prose often contains one code-looking line; try the lines on their own.
        trees = [parse_quietly(line) for line in lines]
        return any(item is not None and _looks_like_code(item) for item in trees)
    return _looks_like_code(tree)


def _looks_like_code(tree: ast.Module) -> bool:
    if not tree.body:
        return False
    for statement in tree.body:
        if isinstance(statement, ast.AnnAssign):
            return False  # "Note: something" style prose parses as an annotation
        if isinstance(statement, ast.Expr) and isinstance(
            statement.value, ast.Name | ast.Constant | ast.Attribute
        ):
            return False  # a single word or dotted name
    return True


def _cognitive_complexity(function: ast.AST, lines: list[str]) -> int:
    """SonarSource's cognitive complexity: +1 for each break in linear flow, plus the
    current nesting depth for structures that nest. Nested functions count towards the
    enclosing one, one level deeper."""
    total = 0

    def is_elif(node: ast.If) -> bool:
        # The AST cannot tell `elif x:` from `else:` + `if x:`; the source line can.
        return node.lineno <= len(lines) and lines[node.lineno - 1].lstrip().startswith("elif")

    def visit(node: ast.AST, nesting: int, parent: ast.AST | None = None) -> None:
        nonlocal total
        if isinstance(node, ast.If):
            total += 1 + nesting
            visit(node.test, nesting, node)
            for child in node.body:
                visit(child, nesting + 1, node)
            orelse = node.orelse
            while orelse:
                if len(orelse) == 1 and isinstance(orelse[0], ast.If) and is_elif(orelse[0]):
                    branch = orelse[0]
                    total += 1
                    visit(branch.test, nesting, branch)
                    for child in branch.body:
                        visit(child, nesting + 1, branch)
                    orelse = branch.orelse
                else:
                    total += 1
                    for child in orelse:
                        visit(child, nesting + 1, node)
                    orelse = []
            return
        if isinstance(node, _LOOPS):
            total += 1 + nesting
            header = [node.test] if isinstance(node, ast.While) else [node.target, node.iter]
            for child in header:
                visit(child, nesting, node)
            for child in node.body:
                visit(child, nesting + 1, node)
            if node.orelse:
                total += 1
                for child in node.orelse:
                    visit(child, nesting + 1, node)
            return
        if isinstance(node, ast.ExceptHandler):
            total += 1 + nesting
            for child in node.body:
                visit(child, nesting + 1, node)
            return
        if isinstance(node, ast.IfExp):
            total += 1 + nesting
            for child in (node.test, node.body, node.orelse):
                visit(child, nesting + 1, node)
            return
        if isinstance(node, getattr(ast, "Match", ())):
            total += 1 + nesting
            for case in node.cases:
                for child in case.body:
                    visit(child, nesting + 1, node)
            return
        if isinstance(node, ast.BoolOp):
            if not (isinstance(parent, ast.BoolOp) and type(parent.op) is type(node.op)):
                total += 1
            for child in node.values:
                visit(child, nesting, node)
            return
        if node is not function and isinstance(node, _FUNCTIONS | ast.Lambda):
            for child in ast.iter_child_nodes(node):
                visit(child, nesting + 1, node)
            return
        for child in ast.iter_child_nodes(node):
            visit(child, nesting, node)

    visit(function, 0)
    return total
