#!/usr/bin/env python3
"""Fetching, errors and output shared by this skill's commands."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402


class InputError(ValueError):
    """Exit 2: the caller asked for something that cannot be looked up."""


class SourceError(ValueError):
    """Exit 6: the source answered with something this skill cannot read safely."""


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **{"allow_abbrev": False, **kwargs})

    def error(self, message):
        raise InputError(message)


def fetch(url, host, *, accept="text/html,application/xhtml+xml", max_bytes=4_000_000, timeout=20, as_json=False):
    """The whole reply for exactly this address, or a typed failure."""
    body, _, _ = nzfetch.fetch_bytes(url, allowed_hosts=[host], timeout=timeout, max_bytes=max_bytes,
                                     accept=accept, expect_json=as_json, same_page=True)
    return body


def text_of(body):
    try:
        return body.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SourceError(f"the reply is not UTF-8 text ({exc.reason})") from None


def json_of(body):
    try:
        return json.loads(text_of(body))
    except json.JSONDecodeError as exc:
        raise SourceError(f"the reply is not JSON ({exc.msg})") from None


def plain(text):
    """For comparing only: case, accents, quotes, dashes and odd spaces do not matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def local_time(utc):
    return datetime.fromisoformat(utc.replace("Z", "+00:00")).astimezone(NZ).strftime("%d %b %Y %H:%M %Z")


def execute(argv, build, commands, show, publisher, source_url):
    """Run one command. A command returns (records, facts); facts go into meta beside the provenance."""
    argv = sys.argv[1:] if argv is None else list(argv)
    where = {"url": source_url}
    as_json = "--json" in argv
    try:
        args = cli_args.parse(build(), argv)
        records, facts = commands[args.command](args, where)
        known = {k: facts.pop(k, None) for k in ("licence", "latest_data", "retrieved_at")}
        meta = provenance(facts.pop("source_url", where["url"]), publisher, **known)
        meta.update(facts)
        result, code = result_envelope(records, meta), 0
    except InputError as exc:
        code, message, wait = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        message = f"network error: {exc}" if code != 6 else f"the source page has moved or changed: {exc}"
        wait = nzfetch.wait_with(code, exc.retry_after)
    except (SourceError, nzfetch.WrongPage) as exc:
        code, message, wait = 6, f"unexpected source data: {exc}", nzfetch.wait_with(6)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError) as exc:
        code, message, wait = 6, f"unexpected source data: {type(exc).__name__}: {exc}", nzfetch.wait_with(6)
    if code:
        result = error_envelope(code, message, provenance(where["url"], publisher), retry_after=wait)
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    elif code:
        print(f"error: {message}\nsource: {where['url']}", file=sys.stderr)
    else:
        meta = result["meta"]
        show(args, result["results"], meta)
        if meta.get("partial"):
            print(f"PARTIAL: {meta.get('skipped_count', 0)} record(s) could not be read: {'; '.join(meta.get('skipped', []))}")
        print(f"Data date: {meta.get('latest_data') or 'not stated by the source'}")
        print(f"Source: {meta['source_url']} (retrieved {meta['retrieved_at']}, {local_time(meta['retrieved_at'])})")
    return code
