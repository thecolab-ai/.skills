"""Shared plumbing for this skill: arguments, bounded fetches, error envelopes and text output."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402


class InputError(ValueError):
    """The request itself is wrong."""


class SourceChanged(ValueError):
    """The source answered, but not in the form this skill understands."""


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def address(url: str) -> tuple:
    """A URL without the differences that do not change what is asked for."""
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc.lower().removesuffix(":443"), parts.path.rstrip("/"),
            sorted(parse_qsl(parts.query, keep_blank_values=True)))


def fetch(url: str, hosts: set[str], max_bytes: int, *, expect_json: bool = False) -> bytes:
    """One bounded GET. A redirect to another page is a changed source, not an answer."""
    try:
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=hosts, max_bytes=max_bytes, timeout=25,
                                             expect_json=expect_json)
    except nzfetch.WrongPage as exc:
        raise SourceChanged(str(exc)) from exc
    if address(final) != address(url):
        raise SourceChanged(f"the source redirected {url} to another page")
    return body


def number(minimum: int, maximum: int):
    def convert(value: str) -> int:
        if not value.isascii() or not value.isdigit() or not minimum <= int(value) <= maximum:
            raise argparse.ArgumentTypeError(f"must be a whole number from {minimum} to {maximum}")
        return int(value)
    return convert


def fold(value: object) -> str:
    return " ".join(str(value or "").casefold().split())


def words(value: str) -> list[str]:
    found = fold(value).split()
    if not found or not any(c.isalnum() for c in value) or len(value) > 200:
        raise InputError("enter some text to search for, up to 200 characters")
    return found


def failure(exc: Exception) -> tuple[int, str, str | None]:
    if isinstance(exc, InputError):
        return 2, str(exc), None
    if isinstance(exc, nzfetch.FetchError):
        gone = isinstance(exc, nzfetch.UnexpectedReply) or exc.status in (404, 410)
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if gone else 5
        return code, f"network error: {exc}", exc.retry_after
    return 6, f"source format changed: {exc}", None


def guarded(argv: list[str], build, source_url: str, publisher: str, licence: str) -> dict:
    """Run a command and turn every expected failure into the error envelope."""
    try:
        rows, meta = build(argv)
        return result_envelope(rows, meta)
    except (InputError, nzfetch.FetchError, SourceChanged, UnicodeDecodeError, json.JSONDecodeError) as exc:
        code, message, retry_after = failure(exc)
        meta = provenance(getattr(exc, "source_url", None) or source_url, publisher, licence=licence)
        return error_envelope(code, message, meta, retry_after=retry_after)


def _print(value: object, indent: str) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if item is None or item == [] or item == "":
                continue
            label = f"{indent}{key.replace('_', ' ')}:"
            if isinstance(item, (dict, list)) and not (isinstance(item, list) and all(isinstance(i, (str, int)) for i in item)):
                print(label)
                _print(item, indent + "  ")
            else:
                text = ", ".join(map(str, item)) if isinstance(item, list) else str(item)
                print(label, text.replace("\n", "\n" + indent + "    "))
    elif isinstance(value, list):
        for item in value:
            _print(item, indent)
            if isinstance(item, dict):
                print()
    else:
        print(f"{indent}{value}")


def finish(data: dict, as_json: bool) -> int:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        for number_, row in enumerate(data["results"], 1):
            print(f"[{number_}]")
            _print(row, "  ")
            print()
        if not data["results"]:
            print("No matching records.\n")
        _print(data["meta"], "")
    return data.get("error", {}).get("code", 0)
