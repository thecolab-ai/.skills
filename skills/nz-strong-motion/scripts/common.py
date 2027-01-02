#!/usr/bin/env python3
"""Arguments, errors and output shared by this skill's commands (stdlib only)."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402
from provenance import error_envelope, geojson_envelope, provenance, result_envelope  # noqa: E402


class InputError(ValueError):
    """The request cannot be answered as asked (exit 2)."""


class NotPublished(Exception):
    """The source answered but does not hold what was asked for (exit 5)."""


class SchemaError(ValueError):
    """The source no longer looks the way this skill reads it (exit 6)."""


class Parser(argparse.ArgumentParser):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message: str) -> None:
        raise InputError(message)


@dataclass
class Answer:
    results: list[dict]
    source_url: str
    latest_data: str | None = None
    extra: dict = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    partial: bool = False


def fold(text: object) -> str:
    """For comparing only: case, macrons, quotes, dashes and spacing do not matter."""
    text = re.sub("['`\u00b4\u02bb\u02bc\u2018\u2019]", "", str(text or ""))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^\w]+|_", " ", text).split())


def needle(text: str, option: str) -> str:
    """The folded search words, refused when nothing searchable is left."""
    folded = fold(text)
    if not folded:
        raise InputError(f"{option} needs letters or digits")
    return folded


def number(value: object, name: str) -> float | int | None:
    """A finite JSON number or null. Anything else means the record is not readable."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or abs(value) == float("inf"):
        raise SchemaError(f"{name} is not a number")
    return value


def iso_date(text: str) -> str:
    """argparse type for YYYY-MM-DD."""
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", text):
        raise argparse.ArgumentTypeError(f"{text!r} is not a YYYY-MM-DD date")
    try:
        return datetime.strptime(text, "%Y-%m-%d").date().isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a real date") from None


def nz_text(when: datetime) -> str:
    return when.astimezone(nztime.NZ).isoformat(timespec="seconds")


def run(argv: list[str] | None, parser_for: Callable[[], argparse.ArgumentParser], answer: Callable[[argparse.Namespace], Answer],
        lines: Callable[[argparse.Namespace, Answer], list[str]], *, source_url: str, publisher: str, licence: str) -> int:
    """Run one command. JSON goes to stdout for --json, errors included."""
    argv = list(sys.argv[1:] if argv is None else argv)
    geojson = "--format=geojson" in argv or ("--format", "geojson") in zip(argv, argv[1:])
    as_json = "--json" in argv or geojson

    def fail(code: int, message: str, retry_after: str | None = None) -> int:
        if as_json:
            meta = provenance(source_url, publisher, licence=licence)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry_after), indent=2, ensure_ascii=False))
        else:
            print(f"error: {message}", file=sys.stderr)
        return code

    try:
        args = cli_args.parse(parser_for(), argv)
        got = answer(args)
    except (InputError, argparse.ArgumentTypeError) as exc:
        return fail(2, str(exc))
    except NotPublished as exc:
        return fail(5, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", getattr(exc, "retry_after", None))
    except nzfetch.UnexpectedReply as exc:
        return fail(6, f"source schema changed: {exc}")
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", getattr(exc, "retry_after", None))
    except (SchemaError, nzfetch.WrongPage) as exc:
        return fail(6, f"source schema changed: {exc}")

    now = datetime.now(timezone.utc)
    meta: dict[str, Any] = provenance(got.source_url, publisher, licence=licence, latest_data=got.latest_data)
    meta["retrieved_at_nz"] = nz_text(now)
    meta["timezone"] = "Pacific/Auckland"
    meta["count"] = len(got.results)
    meta["partial"] = bool(got.partial or got.skipped)
    meta["skipped_count"] = len(got.skipped)
    if got.skipped:
        meta["skipped"] = got.skipped[:20]
    meta.update(got.extra)
    meta["warnings"] = got.warnings
    if geojson:
        features = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [row["longitude"], row["latitude"]]}, "properties": row}
                    for row in got.results]
        print(json.dumps(geojson_envelope(features, meta), indent=2, ensure_ascii=False))
        return 0
    if as_json:
        print(json.dumps(result_envelope(got.results, meta), indent=2, ensure_ascii=False))
        return 0
    if meta["partial"]:
        print("PARTIAL ANSWER: some of what the source publishes could not be read or is missing.")
    for line in lines(args, got):
        print(line)
    for item in got.skipped[:20]:
        print(f"skipped: {item}")
    for warning in got.warnings:
        print(f"note: {warning}")
    if got.latest_data:
        print(f"data as at: {got.latest_data}")
    print(f"source: {publisher}, {got.source_url}")
    print(f"retrieved: {meta['retrieved_at_nz']} (NZ time)")
    return 0
