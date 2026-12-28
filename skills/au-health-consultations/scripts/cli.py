#!/usr/bin/env python3
"""Read public open activities in the Australian Health and TGA consultation hubs."""
import argparse
import html
from html.parser import HTMLParser
import json
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlsplit
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HUBS = {"health": "consultations.health.gov.au", "tga": "consultations.tga.gov.au"}
FINDER = "/consultation_finder/?st=open"
API = "/api/2.4/json_search_results?st=open&fields=extended"
OWNERS = {"health": "Department of Health, Disability and Ageing", "tga": "Therapeutic Goods Administration"}
LICENCE = "Commonwealth copyright. Non-commercial use only. See Department of Health copyright notice."
NOTE = ("Open activities include standing forms and surveys. Dates have no published time or offset "
        "in these feeds. Check each listing for conditions and exact cutoffs.")


def plain(text):
    return normalise(html.unescape(str(text or "")))


def normalise(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower().removesuffix(":443") != requested.netloc
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or search parameters")
    return body.decode("utf-8")


DUPLICATE = object()


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        return DUPLICATE
    return record


def fetch_json(url, **options):
    text = fetch_text(url, accept="application/json,*/*", expect_json=True, **options)
    return json.loads(text, object_pairs_hook=unique_fields)


def count(page, hub):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    title, = re.findall(r"<title>(.*?)</title>", page, re.S)
    title = " ".join(title.split())
    owner = ("Australian Government " if hub == "health" else "") + OWNERS[hub]
    numeric = title == f"Find activities - 0 results - {owner} - Citizen Space"
    if numeric or title == f"Find activities - No results found - {owner} - Citizen Space":
        # The independent open feed must also be an empty array.
        if (not page.rstrip().endswith("</html>")
                or re.search(r"""cs-results-count|/consult_view|rel\s*=\s*['"]?next\b|[?&]page=|"""
                             r"unavailable|maintenance|unable to load|\ufffd", page, re.I)):
            raise ValueError(f"{hub} finder did not confirm an empty list")
        if numeric and not re.search(
                r"""\bid\s*=\s*['"]?(?:consultations|cs-finder-results-container|status)\b|<article\b|<option\b""", page, re.I):
            return 0
        if (page.count('id="consultations"') != 1
                or not re.search(r'<option value="open"\s+selected="selected">Open</option>', page)
                or not re.search(r'id="cs-finder-results-container">\s*<div class="row">\s*'
                                 r'<div class="col-md-12">\s*<p>No results found</p>.*?'
                                 r'<ul id="consultations" class="list-unstyled">\s*</ul>', page, re.S)):
            raise ValueError(f"{hub} finder did not confirm an empty list")
        return 0
    match = re.fullmatch(r"Find activities - ([1-9][0-9]*) results? - (.*?) - Citizen Space", title)
    if not match or match[2] != owner:
        raise ValueError(f"{hub} finder changed")
    total = int(match[1])
    counts = re.findall(r'<p class="cs-results-count">\s*(\d+) results?\s*</p>', page)
    if (not page.rstrip().endswith("</html>") or counts != [str(total)]
            or not re.search(r'<option value="open"\s+selected="selected">Open</option>', page)
            or not re.search(r'<ul id="consultations"[^>]*>\s*<li\s[^>]*data-consultation-state="open"', page)
            or re.search(r"service unavailable|under maintenance|unable to load", page, re.I)):
        raise ValueError(f"{hub} finder did not confirm the open list")
    return total


def field(item, key):
    value = item[key]
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError(f"Invalid activity field {key}")
    return value.strip()


class Overview(HTMLParser):
    """Keep inline words together and separate paragraphs and list items."""

    BLOCKS = {"br", "p", "div", "li", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "blockquote"}

    def __init__(self):
        super().__init__()
        self.parts = []
        self.ignored = None

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.ignored = tag
        elif tag in self.BLOCKS:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag == self.ignored:
            self.ignored = None
        elif tag in self.BLOCKS:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.ignored:
            self.parts.append(data)


def overview_text(value):
    parser = Overview()
    parser.feed(value)
    parser.close()
    text = normalise("".join(parser.parts))
    if not text or parser.ignored:
        raise ValueError("Unreadable activity overview")
    return text


def parse(items, hub, total, today, skipped=None, keyword=None):
    if not isinstance(items, list) or len(items) != total:
        raise ValueError(f"Missing or incomplete {hub} list, expected {total} activities")
    rows = []
    seen = set()
    for index, item in enumerate(items, 1):
        title = None
        try:
            if item is DUPLICATE:
                raise ValueError("Duplicate JSON field")
            if item["status"] != "open" or item["visibility"] != "public":
                raise ValueError("Unexpected activity status or visibility")
            title = field(item, "title")
            link = field(item, "url")
            if (link in seen or not re.fullmatch("https://" + re.escape(HUBS[hub]) +
                                                r"/[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+/consult_view", link)):
                raise ValueError("Duplicate or unexpected consultation link")
            start, end = (datetime.strptime(field(item, k), "%Y/%m/%d").date() for k in ("startdate", "enddate"))
            if not start <= today <= end:
                raise ValueError(f"Stale or inconsistent dates in {hub} open activities")
            department = item.get("department")
            row = dict(hub=hub, title=title, activity_type=field(item, "type_string"),
                       department=department.strip() if isinstance(department, str) and department.strip() else None,
                       start_date=start.isoformat(), end_date=end.isoformat(), url=link)
            if keyword:
                if keyword in plain(title):
                    row["matched_in"] = "title"
                elif keyword in overview_text(field(item, "overview")):
                    row["matched_in"] = "overview"
            seen.add(link)
            rows.append(row)
        except (KeyError, TypeError, ValueError) as exc:
            if skipped is None:
                raise
            name = f" ({title})" if title else ""
            skipped.append(f"{hub} activity {index}{name}: {exc}")
    # A single bad activity can be isolated even if it is the hub's only one.
    # An entire multi-record feed failing validation signals a source problem.
    if len(items) > 1 and not rows:
        raise ValueError(f"No readable public open activities for {hub}")
    return rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    cmd = parser.add_subparsers(required=True).add_parser("find", allow_abbrev=False)
    cmd.add_argument("title", nargs="?")
    cmd.add_argument("--include-overview", action="store_true", help="also match text in activity descriptions")
    cmd.add_argument("--hub", choices=list(HUBS))
    cmd.add_argument("--by", help="include closing dates through YYYY-MM-DD")
    cmd.add_argument("--json", action="store_true")
    hubs = list(HUBS)
    hub = hubs[0]
    try:
        args = parser.parse_args(argv)
        if args.hub:
            hubs = [args.hub]
        if args.title is not None and not plain(args.title):
            raise InputError("Supply title text or omit it")
        if args.include_overview and not args.title:
            raise InputError("Supply search text with --include-overview")
        keyword = plain(args.title) if args.include_overview else None
        if args.by is not None:
            try:
                if datetime.strptime(args.by, "%Y-%m-%d").date().isoformat() != args.by:
                    raise ValueError
            except ValueError:
                raise InputError("Use a valid YYYY-MM-DD closing date")
        sources = {}
        for hub in hubs:
            host = HUBS[hub]
            url = "https://" + host + FINDER
            page = fetch_text(url, allowed_hosts={host}, timeout=12, max_bytes=2_000_000)
            sources[hub] = dict(source_url=url, publisher=OWNERS[hub], total=count(page, hub))
        # Both hubs request a five-second crawl delay between requests to the same host.
        time.sleep(5)
        rows, skipped = [], []
        for hub in hubs:
            host = HUBS[hub]
            items = fetch_json("https://" + host + API, allowed_hosts={host},
                               timeout=12, max_bytes=3_000_000)
            now = datetime.now(timezone.utc)
            sources[hub]["retrieved_at"] = now.isoformat(timespec="seconds").replace("+00:00", "Z")
            today = now.astimezone(ZoneInfo("Australia/Sydney")).date()
            rows.extend(parse(items, hub, sources[hub]["total"], today, skipped, keyword))
    except (ValueError, KeyError, TypeError, RecursionError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        meta = provenance("https://" + HUBS[hub] + FINDER, OWNERS[hub], licence=LICENCE)
        return error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))
    selected = [r for r in rows if (not args.by or r["end_date"] <= args.by)
                and (not args.title or "matched_in" in r or plain(args.title) in plain(r["title"]))]
    selected.sort(key=lambda r: (r["end_date"], r["title"], r["url"]))
    note = NOTE if selected else "No matches in the checked listings. Other opportunities remain unknown. " + NOTE
    if not rows:
        note = "No activities listed. Other opportunities remain unknown. " + NOTE
    elif any(not s["total"] for s in sources.values()):
        unused = ", ".join(h for h in hubs if not sources[h]["total"])
        note = f"No activities listed for {unused}. " + note
    if skipped and not selected:
        meta = provenance(sources[hubs[0]]["source_url"], OWNERS[hubs[0]], licence=LICENCE)
        meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
        return error_envelope(6, f"No verified match. Skipped {len(skipped)}: " + ", ".join(skipped), meta)
    if skipped:
        note = f"Partial. Skipped {len(skipped)}: " + ", ".join(skipped) + ". " + note
    meta = provenance(sources[hubs[0]]["source_url"], " and ".join(OWNERS[h] for h in hubs), licence=LICENCE)
    meta.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=not skipped, sources=sources,
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, note=note)
    return result_envelope(selected, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(LICENCE)
        for hub, info in meta["sources"].items():
            print(f"{hub} | {info['publisher']} | {info['source_url']} | {info['total']} at {info['retrieved_at']}")
        print(f"{meta['returned']} matches in {meta['total']} listings. {meta['note']}")
        for row in data["results"]:
            print(f"\n{row['start_date']} to {row['end_date']} | {row['hub']} | {row['activity_type']}")
            if row["department"]:
                print(row["department"])
            if "matched_in" in row:
                print("Matched in", row["matched_in"])
            print(row["title"], "|", row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
