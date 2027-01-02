#!/usr/bin/env python3
"""Arguments, fetching, error codes and output for this skill (stdlib only)."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402
import nzfetch  # noqa: E402


class Invalid(ValueError):
    """The question cannot be asked as typed (exit 2)."""


class Changed(ValueError):
    """The source no longer looks the way this skill reads it (exit 6)."""


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kw):
        kw.setdefault("allow_abbrev", False)
        super().__init__(*args, **kw)

    def error(self, message):
        raise Invalid(message)


class Source:
    """Fetches from the declared hosts and remembers what was asked for, and when."""

    def __init__(self, publisher, home, licence=None):
        self.publisher, self.home, self.licence = publisher, home, licence
        self.hosts = {urlsplit(home).hostname}
        self.url, self.retrieved = home, None

    def get(self, url, *, same_page=True, max_bytes=32_000_000, expect_json=False):
        self.url = url
        body, _type, _final = nzfetch.fetch_bytes(url, allowed_hosts=self.hosts, timeout=30, same_page=same_page,
                                                  max_bytes=max_bytes, expect_json=expect_json)
        self.retrieved = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        return body

    def page(self, url):
        text = self.get(url).decode("utf-8", "replace")
        if "</html>" not in text.lower():
            raise Changed(f"{url} did not arrive as a whole page")
        return text

    def json(self, url):
        body = self.get(url, expect_json=True)
        try:
            return json.loads(body)
        except ValueError as exc:
            raise Changed(f"{url} did not return JSON") from exc

    def meta(self, **extra):
        latest = extra.pop("latest_data", None)
        url = extra.pop("source_url", self.url)
        meta = provenance(url, self.publisher, licence=self.licence, latest_data=latest, retrieved_at=self.retrieved)
        meta.update(extra)
        return meta


def links(page, base):
    """Every link on the page as (absolute address, visible text)."""
    found = []
    for href, label in re.findall(r"<a\b[^>]*?\bhref=\"([^\"]*)\"[^>]*>(.*?)</a>", page, re.S | re.I):
        found.append((urljoin(base, html.unescape(href)), plain(label)))
    return found


def plain(markup):
    """Visible text of a piece of HTML on one line."""
    markup = re.sub(r"<(script|style)\b.*?</\1>", " ", markup, flags=re.S | re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).replace("\u200b", "").split())


def fold(text):
    """Text for comparing only: case, accents and punctuation no longer matter."""
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^0-9a-z]+", " ", text).split())


def squash(text):
    """For model numbers: as `fold`, with the spaces gone too."""
    return fold(text).replace(" ", "")


def choose(wanted, published, what):
    """The published label meant by `wanted`: the whole label, or a part found in only one label."""
    labels = sorted({p for p in published if p})
    exact = [p for p in labels if fold(p) == fold(wanted)]
    near = exact or [p for p in labels if fold(wanted) and fold(wanted) in fold(p)]
    if len(near) == 1:
        return near[0]
    if near:
        raise Invalid(f"{what} {wanted!r} fits more than one published label: {'; '.join(near)}")
    raise Invalid(f"unknown {what} {wanted!r}. Published labels: {'; '.join(labels)}")


def whole_number(low, high):
    def check(value):
        if not re.fullmatch(r"[0-9]{1,6}", value) or not low <= int(value) <= high:
            raise argparse.ArgumentTypeError(f"must be a whole number from {low} to {high}")
        return int(value)
    return check


def paging(command, default=50, most=500):
    command.add_argument("--limit", type=whole_number(1, most), default=default, help=f"records to return, 1 to {most} (default {default})")
    command.add_argument("--offset", type=whole_number(0, 999_999), default=0, help="records to pass over first")


def cut(rows, args):
    """One page of the matches, and the counts that say whether there are more."""
    part = rows[args.offset:args.offset + args.limit]
    if args.offset and args.offset >= len(rows):
        raise Invalid(f"--offset {args.offset} is past the last of {len(rows)} matches")
    more = args.offset + len(part) < len(rows)
    return part, {"total": len(rows), "returned": len(part), "offset": args.offset, "truncated": more,
                  "next_offset": args.offset + len(part) if more else None}


def left_out(skipped):
    """Counts and names records that could not be read, so a short answer never looks whole."""
    return {"partial": bool(skipped), "skipped_count": len(skipped), "skipped": skipped[:20]}


def run(argv, build, source):
    try:
        args = cli_args.parse(build(), argv)
        results, extra = args.call(args, source)
        return result_envelope(results, source.meta(**extra))
    except Invalid as exc:
        code, message, wait = 2, str(exc), None
    except nzfetch.Blocked as exc:
        code, message, wait = 4, f"network error: {exc}", exc.retry_after
    except nzfetch.FetchError as exc:
        gone = isinstance(exc, nzfetch.UnexpectedReply) or exc.refused_redirect
        code, message, wait = (6, f"the source has changed: {exc}", exc.retry_after) if gone else (5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        detail = str(exc) if isinstance(exc, ValueError) else f"{type(exc).__name__} {exc}"
        code, message, wait = 6, f"the source has changed or could not be read: {detail}", None
    return error_envelope(code, message, source.meta(), retry_after=wait)


def show(value, indent="  "):
    if isinstance(value, dict):
        return "; ".join(f"{k} {show(v)}" for k, v in value.items())
    if isinstance(value, list):
        return " | ".join(show(v) for v in value) or "none"
    return "not published" if value is None else str(value)


def main(argv, build, source):
    argv = sys.argv[1:] if argv is None else argv
    out = run(argv, build, source)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    elif "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        for key, value in out["meta"].items():
            if value not in (None, []):
                print(f"{key}: {show(value)}")
        if not out["results"]:
            print("\nNo matching records.")
        for row in out["results"]:
            print()
            for key, value in row.items():
                print(f"  {key}: {show(value)}")
    return out.get("error", {}).get("code", 0)
