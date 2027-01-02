#!/usr/bin/env python3
"""Argument checks, fetching and error envelopes used by this skill's cli.py."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

CHALLENGE = re.compile(r"your request is being verified|<title>\s*(?:one moment, please|just a moment)", re.I)


class InputError(ValueError):
    """The caller asked for something that does not exist (exit 2)."""


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message):
        raise InputError(message)


def plain(text) -> str:
    """Text for comparing only: case, macrons, quotes, dashes and spacing no longer matter."""
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036]", "", text)
    return " ".join(re.sub(r"[^\w$.%]+", " ", text.casefold()).split()).replace("trademark", "trade mark")


def has_words(query, *texts) -> bool:
    """Whether every word of the query starts a word somewhere in the texts.

    "days" also finds "day". A number must match in full, so 10 does not find 100.
    """
    words = " ".join(plain(t) for t in texts).split()
    wanted = plain(query).split()
    return bool(wanted) and all(any(w == q if q.isdigit() else w.startswith(q) or (len(q) > 3 and q == w + "s") for w in words)
                                for q in wanted)


def query_words(value: str) -> str:
    if not plain(value):
        raise argparse.ArgumentTypeError("give at least one letter or number to search for")
    return value


def positive(value: str) -> int:
    if not re.fullmatch(r"[1-9]\d{0,4}", value):
        raise argparse.ArgumentTypeError("give a whole number of 1 or more")
    return int(value)


def fetch(url: str, host: str, max_bytes: int, **options) -> bytes:
    """One bounded request. The reply must come from the address that was asked for."""
    fetch.url = url
    body, _, _ = nzfetch.fetch_bytes(url, allowed_hosts={host}, same_page=True, max_bytes=max_bytes,
                                     timeout=options.pop("timeout", 15),
                                     is_challenge=lambda text: bool(CHALLENGE.search(text[:5000])), **options)
    return body


def fetch_page(url: str, host: str, max_bytes: int = 2_000_000) -> str:
    page = fetch(url, host, max_bytes, accept="text/html,application/xhtml+xml,*/*;q=0.8",
                 expect_json=False).decode("utf-8")
    if not re.search(r"</html>\s*(?:<!--.*?-->\s*)*$", page, re.S | re.I):
        raise ValueError(f"the page at {url} is cut short")
    return page


def answer(rows, *, source_url, skipped=(), latest=None, retrieved_at=None, **facts) -> dict:
    """A result to print. `facts` go in meta beside the provenance fields."""
    facts = {"returned": len(rows), "partial": bool(skipped), "skipped_count": len(skipped),
             "skipped": list(skipped), **facts}
    return {"rows": rows, "source_url": source_url, "latest": latest, "retrieved_at": retrieved_at, "facts": facts}


def run(argv, build_parser, render, *, source_url, publisher, licence) -> int:
    """Run args.handler and print one envelope. Exit codes follow docs/contracts.md."""
    argv = sys.argv[1:] if argv is None else list(argv)
    as_json, fetch.url = "--json" in argv, source_url
    retry_after = None
    try:
        args = cli_args.parse(build_parser(), argv)
        found = args.handler(args)
        meta = provenance(found["source_url"], publisher, licence=licence, latest_data=found["latest"],
                          retrieved_at=found["retrieved_at"])
        meta.update(found["facts"])
        payload = result_envelope(found["rows"], meta)
        if as_json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            render(args, payload)
            if meta["partial"]:
                print(f"PARTIAL: {meta['skipped_count']} skipped: " + "; ".join(meta["skipped"]))
            for note in meta.get("notes", []):
                print("Note:", note)
            print(f"Source: {meta['source_url']}")
            print(f"Data date: {meta.get('latest_data', 'not stated by the source')} | retrieved {meta['retrieved_at']} (UTC)")
            print(licence)
        return 0
    except BrokenPipeError:  # the reader, such as head, had enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry_after = 4, f"blocked: {exc}", exc.retry_after
    except nzfetch.UnexpectedReply as exc:
        code, message, retry_after = 6, f"source changed: {exc}", exc.retry_after
    except nzfetch.FetchError as exc:
        code, message, retry_after = 5, f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
        code, message = 6, f"source changed, answer withheld: {exc or type(exc).__name__}"
    if as_json:
        meta = provenance(fetch.url, publisher, licence=licence)
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry_after), indent=2, ensure_ascii=False))
    else:
        print(message, file=sys.stderr)
        if retry_after:
            print(f"Retry after: {retry_after}", file=sys.stderr)
    return code
