#!/usr/bin/env python3
"""Fetch, answer and fail the same way for every command of this skill (stdlib only)."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

TIMEOUT = 20
MAX_BYTES = 5_000_000
BLOCKS = frozenset("p br li ul ol div tr table section h1 h2 h3 h4 h5 h6".split())


class InputError(ValueError):
    """The request cannot be answered as asked (exit 2)."""


class SourceChanged(ValueError):
    """The source answered with something this skill cannot read safely (exit 6)."""


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def given(value: str) -> str:
    """An empty value is nearly always a variable that was not set, never 'no filter'."""
    if not plain(value):
        raise argparse.ArgumentTypeError("needs a value with letters or numbers, or leave the option out")
    return value.strip()


def plain(text: Any) -> str:
    """Text for comparing only: case, macrons, apostrophes, dashes and spacing no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f]", "", str(text or ""))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w]+", " ", text).casefold().split())


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "svg"):
            self.skip += 1
        if tag in BLOCKS:
            self.parts.append("\n")
        if tag == "a" and not self.skip:
            href = dict(attrs).get("href")
            if href:
                self.links.append(href.strip())

    def handle_endtag(self, tag):
        if tag in ("script", "style", "svg") and self.skip:
            self.skip -= 1
        if tag in BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def text_and_links(markup: str) -> tuple[str, list[str]]:
    """Readable text, one line per block, and the link targets of a piece of HTML."""
    reader = _Text()
    reader.feed(markup)
    reader.close()
    lines = (" ".join(re.sub("[\u200b\ufeff]", "", line).split()) for line in "".join(reader.parts).split("\n"))
    return "\n".join(line for line in lines if line), reader.links


def one_line(markup: str) -> str:
    return " ".join(text_and_links(markup)[0].split())


def nz_time(utc: str) -> str:
    return datetime.fromisoformat(utc.replace("Z", "+00:00")).astimezone(NZ).isoformat(timespec="seconds")


def collect(records: list[Any], read: Callable[[Any], dict], name: Callable[[Any], str]) -> tuple[list[dict], list[dict]]:
    """Read every record. An odd one is set aside and named, unless most of them are odd."""
    good, skipped = [], []
    for record in records:
        try:
            good.append(read(record))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            try:
                label = name(record)
            except (ValueError, KeyError, TypeError, AttributeError):
                label = "unnamed record"
            skipped.append({"record": str(label)[:120], "reason": f"{type(exc).__name__}: {exc}"[:200]})
    if not good or len(skipped) > len(good):
        raise SourceChanged(f"{len(skipped)} of {len(records)} records could not be read"
                            + (f", first: {skipped[0]['record']} ({skipped[0]['reason']})" if skipped else ""))
    return good, skipped


def fetch(url: str, hosts: tuple[str, ...], *, as_json: bool = False) -> Any:
    options = dict(timeout=TIMEOUT, max_bytes=MAX_BYTES, allowed_hosts=hosts, same_page=True)
    if as_json:
        return empty_page.no_error(nzfetch.fetch_json(url, **options))
    page = nzfetch.fetch_text(url, accept="text/html,application/xhtml+xml", **options)
    if 'window["bobcmn"]' in page and "<main" not in page.lower():
        raise nzfetch.Blocked(f"{url} blocked by a browser challenge")
    if "</html>" not in page[-5000:].lower():
        raise SourceChanged("the page was cut short")
    return page


def run(build: Callable[[], argparse.ArgumentParser], answer: Callable, show: Callable, *,
        name: str, source_url: str, publisher: str, licence: str | None, argv: list[str] | None = None) -> int:
    """Parse, answer and print. ``answer(args)`` returns the results and extra ``meta`` fields."""
    argv = sys.argv[1:] if argv is None else argv
    retry = None
    url = source_url
    try:
        args = build().parse_args(argv)
        url = getattr(args, "url", None) or source_url
        results, extra = answer(args)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        # A page that is gone, or a reply that is not what was asked for, is a changed source, not an outage.
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        lead = "source changed" if code == 6 else "network error"
        message, retry = f"{lead}: {nzfetch.error_text(exc).strip()}", exc.retry_after
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        code, message = 6, f"source changed or unreadable: {exc}"
    else:
        meta: dict[str, Any] = provenance(extra.pop("source_url", url), publisher, licence=licence,
                                          latest_data=extra.pop("latest_data", None))
        meta["retrieved_at_nz"] = nz_time(meta["retrieved_at"])
        meta.update(returned=len(results), partial=bool(extra.get("skipped") or extra.get("partial")))
        meta.update({k: v for k, v in extra.items() if k != "partial"})
        if args.json:
            print(json.dumps(result_envelope(results, meta), ensure_ascii=False, indent=2))
        else:
            show(args, results, meta)
            for note in meta.get("notes", []):
                print(f"Note: {note}")
            if meta["partial"]:
                print(f"PARTIAL: {len(meta.get('skipped', []))} record(s) could not be read: "
                      + "; ".join(s["record"] for s in meta.get("skipped", [])))
            print(f"Source: {meta['source_url']} ({publisher}), data date {meta.get('latest_data', 'not stated by the source')}, "
                  f"retrieved {meta['retrieved_at_nz']} NZ time")
        return 0
    if "--json" in argv:
        meta = provenance(url, publisher, licence=licence)
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry), ensure_ascii=False, indent=2))
    else:
        print(f"{name}: {message}", file=sys.stderr)
    return code
