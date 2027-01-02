#!/usr/bin/env python3
"""Read the Commission's gzipped CSV disclosure files as a stream."""
from __future__ import annotations

import csv
import gzip
import io
import zlib
from typing import Iterator

from support import changed

MAX_ROWS = 5_000_000


def stream(body: bytes, name: str, columns: tuple[str, ...], skipped: list[str]) -> Iterator[dict[str, str]]:
    """Rows with these columns. A row of the wrong length is named in `skipped`; many of them mean the file changed."""
    try:
        with gzip.open(io.BytesIO(body), "rt", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader, [])
            missing = [column for column in columns if column not in header]
            if missing:
                raise changed(f"{name} no longer has column(s): {', '.join(missing)}")
            index = [(column, header.index(column)) for column in columns]
            seen = broken = 0
            for seen, row in enumerate(reader, 1):
                if seen > MAX_ROWS:
                    raise changed(f"{name} has more than {MAX_ROWS} rows")
                if len(row) != len(header):
                    broken += 1
                    skipped.append(f"{name} line {reader.line_num}")
                    continue
                yield {column: row[position] for column, position in index}
            if not seen:
                raise changed(f"{name} has no rows")
            if broken * 100 > seen:
                raise changed(f"{name} has {broken} broken rows out of {seen}")
    except (OSError, EOFError, zlib.error, UnicodeDecodeError, csv.Error) as exc:
        raise changed(f"{name} is not a complete gzipped CSV: {exc}") from exc


def given(raw: str) -> str | None:
    """The text of a field, or None where the source writes NA or nothing."""
    text = raw.strip()
    return None if text in ("", "NA") else text
