"""Fetching, input errors and output shared by this skill's commands."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402


class SourceError(ValueError):
    """The source answered with something other than the data it used to give."""


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url, hosts, limit=8_000_000, json_reply=True):
    body, _, _ = nzfetch.fetch_bytes(url, allowed_hosts=hosts, timeout=10, max_bytes=limit, expect_json=json_reply,
                                     same_page=True)
    return body


def fetch_json(url, hosts, limit=8_000_000):
    try:
        data = json.loads(fetch(url, hosts, limit))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SourceError(f"the reply is not readable JSON ({exc})") from exc
    if not isinstance(data, dict):
        raise SourceError("the reply is not a JSON object")
    return data


def finish(meta, results, skipped=(), warnings=()):
    meta.update(returned=len(results), partial=bool(skipped), skipped_count=len(skipped))
    if skipped:
        meta["skipped"] = list(skipped)[:20]
    if warnings:
        meta["warnings"] = list(warnings)
    return results


def lookup(parser, handlers, argv, url, publisher, licence):
    meta = provenance(url, publisher, licence=licence)
    try:
        args = cli_args.parse(parser, argv)
        return result_envelope(handlers[args.command](args, meta), meta)
    except InputError as exc:
        code, message, wait = 2, str(exc), None
    except nzfetch.Blocked as exc:
        code, message, wait = 4, f"network error: blocked: {exc}", exc.retry_after
    except nzfetch.UnexpectedReply as exc:
        code, message, wait = 6, f"source changed: {exc}", exc.retry_after
    except nzfetch.FetchError as exc:
        code, message, wait = 5, f"network error: {exc}", exc.retry_after
    except ValueError as exc:
        code, message, wait = 6, f"source changed: {exc}", None
    base = {k: meta[k] for k in ("source_url", "publisher", "retrieved_at", "licence") if k in meta}
    return error_envelope(code, message, base, retry_after=wait)


def show(data, argv, line):
    """Print an answer. `line` turns one record into one line of text."""
    failed = data.get("error")
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False, indent=1))
    elif failed:
        print(failed["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        for record in data["results"]:
            print(line(record))
        if not data["results"]:
            print("No matching records.")
        for note in meta.get("warnings", []):
            print("Note:", note)
        if meta["partial"]:
            print(f"PARTIAL, {meta['skipped_count']} skipped:", "; ".join(meta["skipped"]))
        dated = f", data to {meta['latest_data']}" if meta.get("latest_data") else ""
        print(f"Source: {meta['publisher']}, {meta['source_url']}{dated}, retrieved {meta['retrieved_at']}")
    return failed["code"] if failed else 0
