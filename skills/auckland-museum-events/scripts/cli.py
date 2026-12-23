#!/usr/bin/env python3
"""Read Auckland Museum's public weekly calendar cards."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

ROOT = "https://www.aucklandmuseum.com"
SOURCE = ROOT + "/visit/whats-on"
OWNER = "Auckland Museum Trust Board"
NOTICE = ("The weekly selection can include off-site events and dates outside the heading. "
          "Confirm dates, holiday exceptions, prices and availability at the event link.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def today():
    return datetime.now(NZ).date()


def normalise(value):
    return " ".join(unicodedata.normalize("NFD", value.casefold()).replace("\u0304", "").split())


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", fragment)).split())


def one(pattern, content):
    matches = re.findall(pattern, content, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or repeated calendar field")
    return matches[0]


def card(block):
    path = one(r'data-url="([^"]+)"', block)
    if not re.fullmatch(r"/visit/(?:[\w-]+/)*[\w-]+/?", path):
        raise ValueError("Unexpected event path")
    link, title, labels = one(
        r'<div [^>]*class="v1-event-card__title[^"]*"[^>]*>\s*<a href="([^"]+)"[^>]*>'
        r'(.*?)</a>\s*</div>(.*?)</article>', block)
    labels = labels.split("<div", 1)[0]
    details = [text(s) for s in re.findall(
        r'<span class="v1-event-card__(?:bold-)?subtitle"[^>]*>(.*?)</span>', labels, re.S)]
    if (path != link or not text(title) or not details or not all(details)
            or len(details) != labels.count("<span") or text(labels) != " ".join(details)):
        raise ValueError("Missing or changed event labels")
    category = None
    if "v1-event-card__type-badge" in block:
        category = text(one(r'v1-event-card__type-badge"[^>]*>.*?</span>(.*?)</div>', block))
        if not category:
            raise ValueError("Empty event type")
    return dict(title=text(title), event_type=category, details=details, url=ROOT + path)


def parse(page, query):
    heading = text(one(r'<h2 id="listing-heading"[^>]*>(.*?)</h2>', page))
    first, last = (datetime.strptime(d, "%A, %d %B %Y").date() for d in heading.split(" - "))
    if last != first + timedelta(days=6) or not first <= today() <= last:
        raise ValueError("Stale or unexpected calendar week")
    shown, total = map(int, one(r'id="listing-count"[^>]*>\s*Showing (\d+) of (\d+) results?\s*</p>', page))
    listing = one(r'<ul [^>]*aria-label="Event results"[^>]*>(.*?)</ul>', page)
    blocks = re.findall(r'<li class="v1-content-listing__item".*?</li>', listing, re.S)
    if (not 0 < shown <= total or len(blocks) != shown or listing.count("<li") != shown
            or "</main>" not in page or ('rel="next"' in page and shown == total)):
        raise ValueError("Empty, truncated or inconsistent event list")
    records = [card(block) for block in blocks]
    if len({r["url"] for r in records}) != shown:
        raise ValueError("Repeated event URL")
    matches = [r for r in records if any(query in normalise(field)
               for field in (r["title"], r["event_type"] or "", *r["details"]))]
    if not matches:
        raise InputError(f"No match among the {shown} visible listings of {total}. Other events unknown.")
    meta = provenance(SOURCE, OWNER, latest_data=first.isoformat())
    meta.update(week_start=first.isoformat(), week_end=last.isoformat(), time_zone="Pacific/Auckland",
                currency="NZD", shown=shown, total=total, returned=len(matches),
                paging_complete=shown == total, notice=NOTICE)
    if shown < total:
        meta["warning"] = "Partial calendar. Only the initial visible cards were searched."
    elif first != today():
        meta["warning"] = "The source week started before today. Some events may have passed."
    return result_envelope(matches, meta)


def lookup(args):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="substring of title, type or displayed details")
    parser.add_argument("--json", action="store_true")
    try:
        opts = parser.parse_args(args)
        query = normalise(opts.query or "")
        if opts.query is not None and not query:
            raise InputError("Supply a non-empty phrase")
        data, _, final = nzfetch.fetch_bytes(SOURCE, timeout=16, max_bytes=1_000_000,
                                              allowed_hosts={"www.aucklandmuseum.com"}, expect_json=False)
        if final != SOURCE:
            raise ValueError("Calendar moved")
        return parse(data.decode("utf-8"), query)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(SOURCE, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(SOURCE, OWNER), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Invalid weekly calendar: {exc}", provenance(SOURCE, OWNER))


def main(args):
    data = lookup(args)
    meta = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | {SOURCE} | retrieved {meta['retrieved_at']}")
        print(f"{meta['week_start']} to {meta['week_end']} Pacific/Auckland | NZD | "
              f"{meta['returned']} matches, searched {meta['shown']} of {meta['total']}")
        print(meta["notice"])
        if "warning" in meta:
            print(meta["warning"])
        for r in data["results"]:
            print(" | ".join(x for x in (r["title"], r["event_type"], *r["details"]) if x))
            print(r["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
