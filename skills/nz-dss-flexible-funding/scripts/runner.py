"""Argument, error and text handling for this skill's CLI."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

from provenance import error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402


class InputError(ValueError):
    """A request this skill cannot answer as asked."""


class SourceChanged(ValueError):
    """The source replied, but not with the data this skill was built to read."""


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message):
        raise InputError(message)


def number(low, high):
    """An argparse whole-number type with limits."""
    def convert(text):
        if not text.isascii() or not text.isdigit() or not low <= int(text) <= high:
            raise argparse.ArgumentTypeError(f"must be a whole number from {low} to {high}")
        return int(text)
    return convert


def nz_time(when):
    """A New Zealand timestamp with its offset, minding daylight saving."""
    return when.astimezone(nztime.NZ).isoformat(timespec="seconds")


def page(rows, args, meta):
    """Cut one page and say what was left out."""
    if args.offset and args.offset >= len(rows):
        raise InputError(f"--offset {args.offset} is past the end. There are {len(rows)} matching records.")
    shown = rows[args.offset:args.offset + args.limit]
    after = args.offset + len(shown)
    meta.update(total=len(rows), returned=len(shown), offset=args.offset,
                next_offset=after if after < len(rows) else None)
    if len(shown) < len(rows):
        meta["warnings"].append(f"Showing {len(shown)} of {len(rows)} matching records. Use --limit and --offset for the rest.")
    return shown


def add_paging(parser, default=50):
    parser.add_argument("--limit", type=number(1, 500), default=default, help=f"records to return (default {default}, maximum 500)")
    parser.add_argument("--offset", type=number(0, 100000), default=0, help="matching records to pass over first")


def failure(exc, meta):
    """Turn any expected failure into the repository's error envelope."""
    if isinstance(exc, InputError):
        return error_envelope(2, str(exc), meta)
    if isinstance(exc, nzfetch.Blocked):
        return error_envelope(4, f"network error: blocked: {exc}", meta, retry_after=exc.retry_after)
    if isinstance(exc, nzfetch.UnexpectedReply):
        return error_envelope(6, f"The source sent an unexpected reply: {exc}", meta)
    if isinstance(exc, nzfetch.FetchError):
        if exc.status in (404, 410):
            return error_envelope(6, f"The source address is gone (HTTP {exc.status}): {exc}", meta)
        return error_envelope(5, f"network error: {exc}", meta, retry_after=exc.retry_after)
    if isinstance(exc, (SourceChanged, nzfetch.WrongPage)):
        return error_envelope(6, str(exc), meta)
    return error_envelope(6, f"The source format changed, so no answer can be trusted ({type(exc).__name__}: {exc}).", meta)


EXPECTED = (nzfetch.FetchError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError)


def show(value, indent=""):
    """Print a value so that nothing in the JSON answer is missing from the text one."""
    for key, item in value.items():
        label = f"{indent}{key.replace('_', ' ')}:"
        if isinstance(item, dict):
            print(label)
            show(item, indent + "  ")
        elif isinstance(item, list) and any(isinstance(part, dict) for part in item):
            print(label)
            for part in item:
                if isinstance(part, dict):
                    print(f"{indent}  -")
                    show(part, indent + "    ")
                else:
                    print(f"{indent}  - {part}")
        elif isinstance(item, list) and any(len(str(part)) > 60 or "," in str(part) for part in item):
            print(label)
            for part in item:
                print(f"{indent}  - {part}")
        elif isinstance(item, list):
            print(label, ", ".join(map(str, item)) or "none")
        else:
            print(label, "not given" if item is None else item)


def main(argv, lookup, source):
    argv = sys.argv[1:] if argv is None else argv
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        payload = lookup(argv)
    except EXPECTED as exc:
        payload = failure(exc, dict(source(), retrieved_at=started.replace("+00:00", "Z")))
    error = payload.get("error")
    try:
        write(payload, error, "--json" in argv or any(word.startswith("--format") for word in argv))
        sys.stdout.flush()
    except BrokenPipeError:  # the reader stopped early, as `head` does
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return error["code"] if error else 0


def write(payload, error, as_json):
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    elif error:
        wait = f" (retry after: {error['retry_after']})" if error.get("retry_after") else ""
        print(error["message"] + wait, file=sys.stderr)
    else:
        for row in payload["results"]:
            show(row)
            print()
        if not payload["results"]:
            print("No matching records.\n")
        show(payload["meta"])
