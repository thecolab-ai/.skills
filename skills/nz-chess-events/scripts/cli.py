#!/usr/bin/env python3
"""Read the first page of the New Zealand Chess Federation events calendar."""
import argparse
import unicodedata
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "New Zealand Chess Federation"
HOST = "compete.newzealandchess.co.nz"
URL = "https://" + HOST + "/"
NOTE = ("Partial calendar, first page only. Update date, entries and cancellations unknown. "
        "Tournament ranges only, not daily rounds. Local times assumed, zone not published.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)



def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def matches(query, row):
    venue = plain(row["venue"])
    return (query in plain(row["title"]) or query in venue
            or re.sub(r"\bmount\b", "mt", query) in re.sub(r"\bmount\b", "mt", venue)
            or any(query in plain(tag) for tag in row["categories"]))


def endpoint(text):
    day, sep, clock = text.partition(" @ ")
    stamp = datetime.strptime(day, "%B %d, %Y")
    if sep:
        datetime.strptime(clock, "%I:%M %p")
    return stamp.date().isoformat(), clock or None


def card(block):
    path, = re.findall(r'<a href="([^"]+)" class="wpem-event-action-url [^"]*">', block)
    if not re.fullmatch(re.escape(URL) + r"event/[a-z0-9-]+/", path) or "</a>" not in block:
        raise ValueError("Unrecognised event link")

    def field(name):
        raw, = re.findall(r'class="wpem-' + name + r'">([^<]+)</', block)
        value = " ".join(html.unescape(raw).split())
        if not value:
            raise ValueError("Blank event field")
        return value

    dates = field("event-date-time-text")
    start, end = dates.split("-")
    first, begins = endpoint(start.strip())
    last, ends = endpoint(end.strip()) if end.strip() else (None, None)
    if last and last < first:
        raise ValueError("Dates out of order")
    categories = []
    for classes in re.findall(r'\bclass="([^"]*)"', block.partition("</a>")[0]):
        tokens = classes.split()
        if "event_listing" not in tokens and "wpem-event-action-url" not in tokens:
            continue
        for token in tokens:
            tag = re.fullmatch(r"event_listing_category-([a-z0-9-]+)", token)
            if tag and tag[1] not in categories:
                categories.append(tag[1])
    return dict(title=field("heading-text"), venue=field("event-location-text"), url=path,
                categories=categories,
                dates=dates, start_date=first, start_time=begins, end_date=last, end_time=ends)


def parse(page):
    # Keep the listing boundary, but never count cards inside comments or templates.
    boundary = "<!-- .wpem-event-listings-instance -->"
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>",
                  lambda m: boundary if m[0] == boundary else " ", page, flags=re.I | re.S)
    relations = re.findall(r"""\srel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I)
    if ("</html>" not in page or "</main>" not in page or "\ufffd" in page
            or "load_more_events" in page.lower()
            or any("next" in rel.strip("\"'").lower().split() for rel in relations)):
        raise ValueError("Incomplete or newly paged listings")
    limit, = re.findall(r'data-show_pagination="false" data-per_page="([1-9]\d*)"', page)
    section, tail = page.split(boundary)
    prefix, *blocks = section.split('<div class="wpem-event-box-col ')
    if not blocks:
        raise ValueError("No verifiable calendar entries")
    if (len(blocks) > int(limit) or "</main>" not in tail
            or any(marker in prefix or marker in tail or any(b.count(marker) > 1 for b in blocks)
                   for marker in ("wpem-event-action-url", "wpem-event-date-time-text"))):
        raise ValueError("Unverified event count")
    rows, skipped, seen = [], [], set()
    for position, block in enumerate(blocks, 1):
        try:
            row = card(block)
            if row["url"] in seen:
                raise ValueError("Repeated event")
        except ValueError:
            heading = re.search(r'class="wpem-heading-text">([^<]+)</', block)
            name = " ".join(html.unescape(heading[1]).split()) if heading else ""
            skipped.append(name or f"event {position}")
            continue
        rows.append(row)
        seen.add(row["url"])
    if not rows:
        raise ValueError("No verifiable calendar entries")
    return rows, int(limit), skipped


def fetch_reply(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=700000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--on", help="Date within listed range YYYY-MM-DD")
    parser.add_argument("--search", help="Part of a title, venue or category")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.on is not None:
            try:
                if datetime.strptime(args.on, "%Y-%m-%d").date().isoformat() != args.on:
                    raise ValueError
            except ValueError:
                raise Invalid("Use YYYY-MM-DD")
        query = plain(args.search)
        if args.search is not None and not query:
            raise Invalid("Supply a nonblank search")
        page = fetch_reply(url)
        listed, limit, skipped = parse(page)
        count = len(listed) + len(skipped)
        latest = max((r["end_date"] or r["start_date"] for r in listed), default=None)
        rows = [r for r in listed if matches(query, r)
                and (not args.on or r["start_date"] <= args.on <= (r["end_date"] or r["start_date"]))]
        if not rows:
            if skipped:
                raise ValueError(f"Cannot rule out matches in {len(skipped)} skipped events: {', '.join(skipped)}")
            raise Invalid("No matching date, title, venue or category on the first page. Other events unknown.")
        warning = NOTE
        if skipped:
            warning += f" Skipped {len(skipped)}: {', '.join(skipped)}. Latest date covers verified events only."
        elif latest < datetime.now(NZ).date().isoformat():
            warning += " All listed tournaments have passed."
        meta = provenance(url, OWNER, latest_data=latest)
        meta.update(listed=count, page_limit=limit, returned=len(rows), total=None, partial=True,
                    skipped_count=len(skipped), skipped=skipped,
                    paging_complete=False, warning=warning)
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify calendar: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {url} | retrieved {meta['retrieved_at']} | {len(rows)}/{count} on first page (limit {limit})")
        print(warning)
        for r in rows:
            print(r["title"], r["dates"].removesuffix(" -") + (" (end unknown)" if not r["end_date"] else ""),
                  r["venue"], *r["categories"], r["url"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
