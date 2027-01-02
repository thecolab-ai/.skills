"""Command-line plumbing for this skill: input errors, failure codes and output."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from provenance import error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402


class InputError(ValueError):
    """The question cannot be answered as asked: exit 2."""


class Changed(ValueError):
    """The source answered with something this skill cannot vouch for: exit 6."""


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **options):
        super().__init__(*args, allow_abbrev=False, **options)

    def error(self, message):
        raise InputError(message)


def failure(exc):
    """Exit code, message and any wait for a failed request or unusable reply."""
    if isinstance(exc, nzfetch.Blocked):
        return 4, f"network error: blocked or rate-limited: {exc}", exc.retry_after
    if isinstance(exc, nzfetch.UnexpectedReply):
        return 6, f"the source rejected the request, so it may have changed: {exc}", exc.retry_after
    if isinstance(exc, nzfetch.FetchError):
        return 5, f"network error: {exc}", exc.retry_after
    return 6, f"the source has changed or sent something unreadable: {exc}", None


def run(argv, parser, answer, show, *, source_url, publisher, licence=None):
    """Run one command. `answer(args)` returns (results, extra meta); `show` prints it as text."""
    as_json = "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv)
    meta = provenance(source_url, publisher, licence=licence)
    try:
        for before, word in zip(["", *argv], argv):
            if not word.strip() or word.startswith("--") and word.endswith("="):
                raise InputError(f"{before or word or 'an argument'} was given an empty value: give a value or leave it out")
        args = parser.parse_args(argv)
        results, extra = answer(args)
        meta = {**provenance(source_url, publisher, licence=licence), **extra}
        payload, code = result_envelope(results, meta), 0
        if getattr(args, "format", None) == "geojson":
            payload = geojson_envelope([{
                "type": "Feature", "properties": row,
                "geometry": None if row["lon"] is None else {"type": "Point", "coordinates": [row["lon"], row["lat"]]},
            } for row in results], meta)
    except InputError as exc:
        payload, code = error_envelope(2, str(exc), meta), 2
    except (nzfetch.FetchError, ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
        code, message, wait = failure(exc)
        payload = error_envelope(code, message, meta, retry_after=wait)
    try:
        if as_json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        elif code:
            print(f"error: {payload['error']['message']}\nsource: {source_url}", file=sys.stderr)
        else:
            show(payload)
            print(f"\nSource: {meta['source_url']} ({publisher})")
            if meta.get("latest_data"):
                print(f"Source date: {meta['latest_data']}")
            if licence:
                print(f"Licence: {licence}")
            print(f"Retrieved: {meta['retrieved_at']}")
            for warning in meta.get("warnings", []):
                print(f"Note: {warning}")
        sys.stdout.flush()
    except BrokenPipeError:
        sys.stderr.close()
    return code
