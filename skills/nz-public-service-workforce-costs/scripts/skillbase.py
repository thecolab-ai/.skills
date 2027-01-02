"""Shared plumbing for this skill's CLI: polite fetching, typed errors, provenance and text output."""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))

import cli_args  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

_last_request: dict[str, float] = {}


class InputError(ValueError):
    """The question cannot be answered as asked: exit 2."""


class SourceChanged(ValueError):
    """The source answered in a shape this skill does not know: exit 6."""


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message):
        raise InputError(message)


def pace(url: str, gap: float) -> None:
    """Wait so that requests to one host start at least `gap` seconds apart."""
    host = urlsplit(url).netloc
    wait = _last_request.get(host, float("-inf")) + gap - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _last_request[host] = time.monotonic()


def get_text(url: str, hosts: set[str], *, gap: float = 1.0, timeout: int = 30) -> str:
    pace(url, gap)
    return nzfetch.fetch_text(url, timeout=timeout, allowed_hosts=hosts, same_page=True)


def get_bytes(url: str, hosts: set[str], *, gap: float = 1.0, timeout: int = 60) -> bytes:
    pace(url, gap)
    return nzfetch.fetch_bytes(url, timeout=timeout, allowed_hosts=hosts, same_page=True)[0]


def nz_time(stamp: str) -> str:
    """A UTC timestamp as New Zealand wall-clock time, named NZST or NZDT."""
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(nztime.NZ).strftime("%Y-%m-%d %H:%M %Z")


def mark_partial(meta: dict, skipped: list[dict]) -> dict:
    """Say plainly that some source records could not be read, and which."""
    if skipped:
        meta["partial"] = True
        meta["skipped_count"] = len(skipped)
        meta["skipped"] = skipped[:20]
    return meta


def text(value) -> str:
    if value is None:
        return "not published"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:,.4f}".rstrip("0").rstrip(".")
    if isinstance(value, dict):
        return "; ".join(f"{key.replace('_', ' ')}: {text(item)}" for key, item in value.items())
    if isinstance(value, list):
        return "; ".join(text(item) for item in value) or "none"
    if isinstance(value, int) and abs(value) >= 10000:
        return f"{value:,}"
    return str(value)


def show(rows: list[dict], meta: dict, title: str) -> None:
    for row in rows:
        print(text(row.get(title)))
        for key, value in row.items():
            if key != title:
                print(f"  {key.replace('_', ' ')}: {text(value)}")
    print(f"\n{len(rows)} result{'' if len(rows) == 1 else 's'}.")
    for key, value in meta.items():
        if key not in {"source_url", "publisher", "retrieved_at", "licence", "latest_data", "returned", "partial", "skipped", "skipped_count"}:
            print(f"{key.replace('_', ' ').capitalize()}: {text(value)}")
    if meta.get("partial"):
        print(f"PARTIAL ANSWER: {meta['skipped_count']} source record(s) could not be read and are left out: {text(meta['skipped'])}")
    print(f"Source: {meta['publisher']}, {meta['source_url']}")
    dated = f"Data to: {meta['latest_data']}. " if meta.get("latest_data") else ""
    print(f"{dated}Retrieved: {nz_time(meta['retrieved_at'])}. Licence: {meta.get('licence', 'see SKILL.md')}")


def run(argv: list[str] | None, parser: argparse.ArgumentParser, handlers: dict, *, source_url: str, publisher: str,
        licence: str | None, title: dict[str, str] | str) -> int:
    """Run one command. A handler takes the arguments and returns (rows, meta)."""
    argv = sys.argv[1:] if argv is None else argv
    wait = None
    try:
        args = cli_args.parse(parser, argv)
        rows, meta = handlers[args.command](args)
        meta["returned"] = len(rows)
        if args.json:
            print(json.dumps(result_envelope(rows, meta), indent=2, ensure_ascii=False))
        else:
            show(rows, meta, title if isinstance(title, str) else title[args.command])
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.RateLimited as exc:
        code, message, wait = 4, f"network error: rate limited: {exc}", exc.retry_after
    except nzfetch.Blocked as exc:
        code, message, wait = 4, f"network error: blocked: {exc}", exc.retry_after
    except nzfetch.UnexpectedReply as exc:
        code, message, wait = 6, f"the source refused the request or moved: {exc}", exc.retry_after
    except nzfetch.FetchError as exc:
        code, message, wait = 5, f"network error: {exc}", exc.retry_after
    except ValueError as exc:  # SourceChanged, a redirect elsewhere, or a value that would not parse
        code, message = 6, f"source changed: {exc}"
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(source_url, publisher, licence=licence), retry_after=wait),
                         indent=2, ensure_ascii=False))
    else:
        print(f"{Path(__file__).resolve().parents[1].name}: {message}", file=sys.stderr)
    return code
