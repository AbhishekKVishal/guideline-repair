import subprocess

from guideline_repair.data.dump_extraction import (
    iter_copy_rows,
    parse_copy_header,
    unescape_copy_field,
)
from guideline_repair.data.git_snapshots import SnapshotReader
from guideline_repair.data.issue_survival import (
    DisappearanceKind,
    FileIdentityTracker,
    ReleaseSnapshot,
    assign_occurrences,
    label_snapshots,
    parse_blob,
    sample_one_per_lineage,
)


def _rows(*items):
    return [
        {
            "rule": rule,
            "file_path": path,
            "symbol": symbol,
            "line": line,
            "severity": "MAJOR",
            "issue_type": "CODE_SMELL",
            "message": "m",
            "effort": "5min",
        }
        for rule, path, symbol, line in items
    ]


def _snapshot(index, rows, files=("a.py",), symbols=(("a.py", "f"),)):
    return ReleaseSnapshot(
        index,
        f"v{index}",
        f"c{index}",
        tuple(assign_occurrences(_rows(*rows))),
        frozenset(files),
        frozenset(symbols),
    )


ISSUE = ("S1", "a.py", "f", 10)


def _labels(snapshots):
    return [(item.release_index, item.label, item.kind) for item in label_snapshots(snapshots)]


def test_final_three_releases_are_censored():
    snapshots = [_snapshot(index, [ISSUE]) for index in range(5)]
    assert [item[0] for item in _labels(snapshots)] == [0, 1]


def test_issue_gone_within_window_is_positive_and_after_window_is_negative():
    moved = ("S1", "a.py", "f", 99)  # Same rule and function on another line: still the same.
    snapshots = [
        _snapshot(0, [ISSUE]),
        _snapshot(1, [moved]),
        _snapshot(2, [ISSUE]),
        _snapshot(3, [ISSUE]),
        _snapshot(4, []),
        _snapshot(5, []),
    ]
    assert _labels(snapshots) == [
        (0, 0, DisappearanceKind.SURVIVED),
        (1, 1, DisappearanceKind.FIXED_IN_PLACE),
        (2, 1, DisappearanceKind.FIXED_IN_PLACE),
    ]


def test_deleted_function_and_deleted_file_are_distinguished():
    function_gone = [
        _snapshot(0, [ISSUE]),
        _snapshot(1, [], symbols=()),
        _snapshot(2, [], symbols=()),
        _snapshot(3, [], symbols=()),
    ]
    assert _labels(function_gone) == [(0, 1, DisappearanceKind.FUNCTION_REMOVED)]

    file_gone = [
        _snapshot(0, [ISSUE]),
        _snapshot(1, [], files=(), symbols=()),
        _snapshot(2, [], files=(), symbols=()),
        _snapshot(3, [], files=(), symbols=()),
    ]
    assert _labels(file_gone) == [(0, 1, DisappearanceKind.FILE_REMOVED)]


def test_partial_removal_of_duplicates_is_a_multiset_change():
    two = [("S1", "a.py", "f", 1), ("S1", "a.py", "f", 2)]
    one = [("S1", "a.py", "f", 1)]
    snapshots = [_snapshot(0, two), _snapshot(1, one), _snapshot(2, one), _snapshot(3, one)]
    labels = sorted((item.issue.occurrence, item.label) for item in label_snapshots(snapshots))
    assert labels == [(0, 0), (1, 1)]


def test_lineage_collapses_repeated_observations():
    snapshots = [_snapshot(index, [ISSUE]) for index in range(6)]
    labelled = label_snapshots(snapshots)
    assert len(labelled) == 3
    assert len({item.lineage for item in labelled}) == 1
    assert len(sample_one_per_lineage(labelled, seed=1)) == 1


def test_reappearing_issue_starts_a_new_lineage():
    snapshots = [
        _snapshot(0, [ISSUE]),
        _snapshot(1, []),
        _snapshot(2, [ISSUE]),
        _snapshot(3, [ISSUE]),
        _snapshot(4, [ISSUE]),
        _snapshot(5, [ISSUE]),
    ]
    assert len({item.lineage for item in label_snapshots(snapshots)}) == 2


def test_file_identity_follows_chained_renames():
    tracker = FileIdentityTracker()
    tracker.advance({"jinja2/a.py": "src/jinja2/a.py"})
    assert tracker.identity("src/jinja2/a.py") == "jinja2/a.py"
    tracker.advance({"src/jinja2/a.py": "src/jinja2/b.py"})
    assert tracker.identity("src/jinja2/b.py") == "jinja2/a.py"
    assert tracker.identity("untouched.py") == "untouched.py"


def test_renamed_file_is_not_labelled_as_fixed():
    def snapshot(index, path):
        rows = _rows(("S1", path, "f", 10))
        for row in rows:
            row["file_identity"] = "old/a.py"
        return ReleaseSnapshot(
            index,
            f"v{index}",
            f"c{index}",
            tuple(assign_occurrences(rows)),
            frozenset({"old/a.py"}),
            frozenset({("old/a.py", "f")}),
        )

    snapshots = [snapshot(0, "old/a.py"), *[snapshot(index, "src/a.py") for index in (1, 2, 3)]]
    assert _labels(snapshots) == [(0, 0, DisappearanceKind.SURVIVED)]


def test_directory_move_is_detected_in_a_real_repository(tmp_path):
    def git(*arguments):
        completed = subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *arguments],
            cwd=tmp_path,
            check=True,
            capture_output=True,
            text=True,
        )
        return completed.stdout.strip()

    git("init", "-q")
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "core.py").write_text("def f():\n    return 1\n" * 20, encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "first")
    old_commit = git("rev-parse", "HEAD")
    (tmp_path / "src").mkdir()
    git("mv", "pkg", "src/pkg")
    git("commit", "-qm", "move")
    new_commit = git("rev-parse", "HEAD")

    reader = SnapshotReader(tmp_path)
    assert reader.renames_between(old_commit, new_commit) == {"pkg/core.py": "src/pkg/core.py"}


def test_unparsable_blob_yields_no_locator():
    assert parse_blob("def broken(:\n").locator is None
    parsed = parse_blob("class A:\n    def run(self):\n        pass\n")
    assert parsed.symbols == {"A.run"}
    assert parsed.class_methods == {"run"}


def test_copy_format_decoding():
    assert unescape_copy_field(r"\N") is None
    assert unescape_copy_field(r"a\tb\nc\\d") == "a\tb\nc\\d"
    assert parse_copy_header('COPY public.t (id, "commit", name) FROM stdin;') == [
        "id",
        "commit",
        "name",
    ]
    lines = iter(
        [
            "SET x;\n",
            "COPY public.t (id, name, extra) FROM stdin;\n",
            "1\thello\tskip\n",
            "2\t\\N\tskip\n",
            "\\.\n",
            "ignored\n",
        ]
    )
    assert list(iter_copy_rows(lines, ("name", "id"))) == [
        {"name": "hello", "id": "1"},
        {"name": None, "id": "2"},
    ]
