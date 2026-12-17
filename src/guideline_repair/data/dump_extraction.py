"""Stream tables out of the dataset's PostgreSQL dump into Parquet files.

The figshare record ships a 6 GB ``pg_dump`` custom-format archive. ``pg_restore``
can decode that archive to SQL without a running server, so we read its ``COPY``
output directly and keep only the columns the study needs. This avoids restoring
tens of gigabytes into a database just to read four tables.
"""

from __future__ import annotations

import io
import subprocess
from collections.abc import Iterator, Sequence
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from guideline_repair.paths import DATASET_DUMP, INTERIM_DATA_DIR, PG_RESTORE

BATCH_ROWS = 200_000

# Column subsets per table. Everything is read as text and typed later.
TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "repositories": ("id", "name", "url", "owner", "language", "stargazers_count"),
    "release": (
        "id",
        "tag_name",
        "commit",
        "draft",
        "prerelease",
        "published_at",
        "repository_id",
    ),
    "sq_analysis": (
        "id",
        "commit_sha",
        "analysis_date",
        "status",
        "sq_version",
        "release_id",
        "repository_id",
        "sq_project_id",
    ),
    "sq_issue": (
        "id",
        "severity",
        "component",
        "project",
        "message",
        "line",
        "commit_sha",
        "sq_version",
        "effort",
        "hash",
        "rule",
        "status",
        "resolution",
        "type",
        "tags",
        "creation_date",
        "sq_analysis_id",
    ),
}

_ESCAPES = {
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "v": "\v",
    "\\": "\\",
}


def unescape_copy_field(field: str) -> str | None:
    r"""Decode one field of PostgreSQL ``COPY ... TEXT`` output (``\N`` is NULL)."""
    if field == r"\N":
        return None
    if "\\" not in field:
        return field
    out: list[str] = []
    index = 0
    while index < len(field):
        char = field[index]
        if char == "\\" and index + 1 < len(field):
            out.append(_ESCAPES.get(field[index + 1], field[index + 1]))
            index += 2
        else:
            out.append(char)
            index += 1
    return "".join(out)


def parse_copy_header(line: str) -> list[str]:
    """Return the column names from a ``COPY public.t (a, "b", c) FROM stdin;`` line."""
    start, end = line.index("(") + 1, line.rindex(")")
    return [column.strip().strip('"') for column in line[start:end].split(",")]


def iter_copy_rows(
    lines: Iterator[str], columns: Sequence[str]
) -> Iterator[dict[str, str | None]]:
    """Yield selected columns from decoded ``pg_restore`` SQL output."""
    positions: list[tuple[str, int]] | None = None
    for line in lines:
        if positions is None:
            if line.startswith("COPY "):
                header = parse_copy_header(line)
                missing = [column for column in columns if column not in header]
                if missing:
                    raise ValueError(f"Columns missing from dump: {missing}")
                positions = [(column, header.index(column)) for column in columns]
            continue
        # COPY escapes embedded newlines, so these can only be line terminators.
        stripped = line.rstrip("\r\n")
        if stripped == r"\.":
            return
        fields = stripped.split("\t")
        yield {column: unescape_copy_field(fields[pos]) for column, pos in positions}


def extract_table(
    table: str,
    output_path: Path,
    dump_path: Path = DATASET_DUMP,
    pg_restore: Path = PG_RESTORE,
) -> int:
    """Extract one table to Parquet and return the number of rows written."""
    columns = TABLE_COLUMNS[table]
    schema = pa.schema([(column, pa.string()) for column in columns])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(".parquet.tmp")

    command = [str(pg_restore), "--data-only", "-t", table, "-f", "-", str(dump_path)]
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        bufsize=1024 * 1024,
    )
    assert process.stdout is not None
    text_stream = io.TextIOWrapper(process.stdout, encoding="utf-8", errors="replace", newline="\n")

    total = 0
    batch: list[dict[str, str | None]] = []
    with pq.ParquetWriter(temporary_path, schema, compression="zstd") as writer:
        for row in iter_copy_rows(text_stream, columns):
            batch.append(row)
            if len(batch) >= BATCH_ROWS:
                writer.write_table(pa.Table.from_pylist(batch, schema=schema))
                total += len(batch)
                batch.clear()
        if batch:
            writer.write_table(pa.Table.from_pylist(batch, schema=schema))
            total += len(batch)

    # Drain the rest of the stream so pg_restore can exit cleanly.
    for _ in text_stream:
        pass
    assert process.stderr is not None
    error_output = process.stderr.read()
    if process.wait() != 0:
        temporary_path.unlink(missing_ok=True)
        raise RuntimeError(f"pg_restore failed for {table}: {error_output}")

    temporary_path.replace(output_path)
    return total


def extract_all_tables(output_dir: Path = INTERIM_DATA_DIR / "dump_tables") -> dict[str, int]:
    """Extract every table the study uses; existing files are left in place."""
    counts: dict[str, int] = {}
    for table in TABLE_COLUMNS:
        target = output_dir / f"{table}.parquet"
        if target.exists():
            counts[table] = pq.read_metadata(target).num_rows
            continue
        counts[table] = extract_table(table, target)
    return counts


if __name__ == "__main__":
    for name, rows in extract_all_tables().items():
        print(f"{name}: {rows:,} rows")
