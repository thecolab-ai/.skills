#!/usr/bin/env python3
"""Fetching, argument errors and output shared by this skill's commands."""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

from provenance import error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402,F401  (used by cli.py)


class Invalid(ValueError):
    """The request itself cannot be answered: exit 2."""


class Changed(ValueError):
    """The source no longer looks the way this skill reads it: exit 6."""


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message):
        raise Invalid(message)


def plain(text) -> str:
    """Text for comparing only: case, macrons, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036]", "", html.unescape(str(text or "")))
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return " ".join(re.sub("[-_/\u2010-\u2015\u2212]", " ", text).casefold().split())


def iso_date(text: str) -> date:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise argparse.ArgumentTypeError(f"{text!r} is not a date written YYYY-MM-DD")
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{text!r} is not a real date") from exc


def positive(text: str) -> int:
    if not re.fullmatch(r"[1-9]\d{0,5}", text):
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number above zero")
    return int(text)


def fetch(url: str, hosts, *, max_bytes: int = 5_000_000, accept: str = "*/*") -> str:
    """One GET to a declared host. Failures carry the address so the error can name it."""
    try:
        body, _, _ = nzfetch.fetch_bytes(url, allowed_hosts=hosts, timeout=20, max_bytes=max_bytes,
                                         accept=accept, expect_json=False, same_page=True)
        return body.decode("utf-8-sig")
    except (nzfetch.FetchError, ValueError) as exc:
        exc.source_url = url
        raise


def rows(text: str, required, read, label: str | None = None):
    """Read CSV text with `read(row)`. Returns the good records and a note for each row left out,
    naming it by its `label` column (the first one by default).

    Missing columns or no readable row at all means the file changed, so nothing is returned.
    """
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    missing = [name for name in required if name not in (reader.fieldnames or [])]
    if missing:
        raise Changed("the file no longer has the column(s) " + ", ".join(missing))
    good, skipped = [], []
    for row in reader:
        try:
            if None in row or None in row.values():
                raise ValueError("wrong number of columns")
            good.append(read(row))
        except (ValueError, KeyError, OverflowError) as exc:
            name = str(row.get(label or reader.fieldnames[0]) or "").strip()[:60]
            skipped.append(f"line {reader.line_num} ({name}): {exc}")
    if not good:
        raise Changed("no readable row in the file" + (f" ({skipped[0]})" if skipped else ""))
    return good, skipped


def note_skipped(meta: dict, skipped: list[str]) -> None:
    """Name what was left out. An answer with gaps says so."""
    meta["partial"] = bool(skipped)
    if skipped:
        meta["skipped_count"] = len(skipped)
        meta["skipped"] = skipped[:20]


def features(results) -> list[dict]:
    return [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]},
             "properties": {k: v for k, v in r.items() if k not in ("longitude", "latitude")}} for r in results]


def run(argv, parser, answer, show, default_url: str, publisher: str, licence: str | None) -> int:
    """Answer one command. `answer(args)` gives (results, meta); `show(args, results, meta)` prints text."""
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = cli_args.parse(parser, argv)
        results, extra = answer(args)
    except (ValueError, OverflowError, csv.Error, nzfetch.FetchError) as exc:
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        else:
            code = 6
        message = f"network error: {exc}" if code in (4, 5) else str(exc) if code == 2 else f"source changed: {exc}"
        if "--json" in argv or "geojson" in argv or "--format=geojson" in argv:
            meta = provenance(getattr(exc, "source_url", default_url), publisher, licence=licence)
            print(json.dumps(error_envelope(code, message, meta, retry_after=getattr(exc, "retry_after", None)),
                             indent=2, ensure_ascii=False))
        else:
            print(f"error: {message}", file=sys.stderr)
        return code
    meta = provenance(extra.pop("source_url", default_url), publisher, licence=licence,
                      latest_data=extra.pop("latest_data", None), retrieved_at=extra.pop("retrieved_at", None))
    meta.update(extra)
    if getattr(args, "format", "") == "geojson":
        print(json.dumps(geojson_envelope(features(results), meta), indent=2, ensure_ascii=False))
        return 0
    if args.json:
        print(json.dumps(result_envelope(results, meta), indent=2, ensure_ascii=False))
        return 0
    show(args, results, meta)
    if meta.get("partial"):
        print(f"PARTIAL: {meta.get('skipped_count', 0)} source record(s) left out: "
              + "; ".join(meta.get("skipped", [])))
    for note in meta.get("notes", []):
        print("Note:", note)
    print(f"Source: {meta['source_url']} ({publisher}); data to {meta.get('latest_data', 'unknown date')}; "
          f"retrieved {meta['retrieved_at']}")
    return 0
