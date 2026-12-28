#!/usr/bin/env python3
"""Read the Australian Auslan Stage Left event calendar."""
import unicodedata
import html
from html.parser import HTMLParser
import argparse
from collections import Counter
from datetime import datetime, date, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Auslan Stage Left"
HOST = "auslanstageleft.com.au"
BASE = f"https://{HOST}"
URL = BASE + "/upcoming-shows/"
STATES = ("act", "nsw", "nt", "qld", "sa", "tas", "vic", "wa")
NOTICE = ("Dates and times as printed, assumed venue local. Zone and update time not stated. "
          "The upcoming list can include past events. Check the linked event for changes, "
          "interpretation arrangements and ticket restrictions. Availability unknown.")
HIDDEN = re.compile(r"""<(?:del|strike|s|template|script|style)\b|line-through|\shidden\b|aria-hidden\s*=\s*["']?true"""
                    r"""|\sclass\s*=\s*["']?(?:hidden|d-none)\b"""
                    r"|display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)|\ufffd", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class PageLinks(HTMLParser):
    """Check link relations regardless of quoting, token order or whitespace."""

    def __init__(self):
        super().__init__()
        self.canonicals = []

    def handle_starttag(self, tag, attrs):
        if tag not in ("link", "a", "area"):
            return
        attributes = dict(attrs)
        relations = (attributes.get("rel") or "").lower().split()
        if "next" in relations:
            raise ValueError("Unexpected pagination")
        if tag == "link" and "canonical" in relations:
            self.canonicals.append(attributes.get("href"))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def clean(raw):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def one(pattern, text):
    item, = re.findall(pattern, text, re.S)
    return item


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=2000000)
    if final.rstrip("/") != url.rstrip("/"):
        raise ValueError("Redirected to a different page")
    page = raw.decode("utf-8", "replace")
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    links = PageLinks()
    links.feed(page)
    links.close()
    if (links.canonicals != [url] or "</html>" not in page or
            re.search(r"em-pagination|>Load more<", page, re.I)):
        raise ValueError("Wrong, truncated or paginated calendar page")
    return page


def dates(text):
    values = []
    for label in re.split(r"\s*[-‐‑‒–—―−]\s*", text):
        value = datetime.strptime(label, "%A %B %d, %Y").date()
        if value.strftime("%A") != label.split()[0]:
            raise ValueError("Inconsistent weekday")
        values.append(value.isoformat())
    if len(values) > 2 or values[0] > values[-1]:
        raise ValueError("Invalid date range")
    return values[0], values[-1]


def event(card, now):
    if HIDDEN.search(card):
        raise ValueError
    url, title = one(r'<h3>\s*<a href="([^"]+)">(.*?)</a>\s*</h3>', card)
    slug = one(re.escape(BASE) + r"/events/([a-z0-9-]+)/$", url)
    if re.findall(r'<a\b[^>]*href="([^"]+)"', card) != [url] * 3:
        raise ValueError
    title = clean(title)
    location = clean(one(r'<span class="event-list-grid-description-location">(.*?)</span>', card))
    start, end = dates(clean(one(r'<span class="event-list-grid-description-date">(.*?)</span>', card)))
    if not title or not location or "\ufffd" in title + location:
        raise ValueError
    # A description can mention a sold-out previous tour. Keep only a leading label.
    description = clean(" ".join(re.findall(r"<p\b[^>]*>(.*?)</p>", card, re.S)))
    label = re.match(r"(?:sold out|cancelled|postponed|rescheduled|fully booked)\b", description, re.I)
    # Some listings only describe access to a specific part of the event.
    access = re.match(r"Auslan access to .+?(?:[.!?](?=\s|$)|$)", description, re.I)
    # Across Australian states the calendar day can differ near midnight.
    west, east = [(now + timedelta(hours=h)).date().isoformat() for h in (8, 11)]
    passed = True if end < west else False if end >= east else None
    return dict(event=slug, title=title, start_date=start, end_date=end, location=location,
                listing_label=label[0] if label else None, access_note=access[0] if access else None,
                date_passed=passed, url=url)


def calendar(page, now):
    body = one(r"<h3>(?:All )?Upcoming Events\s*</h3>(.*?)<h3>Past Events</h3>", page)
    blocks = re.split(r'(?=<div class="event-list-grid(?: |"))', body)
    if (not re.search(r'<div class="[^"]*\bem-events-list\b[^"]*"', blocks[0])
            or HIDDEN.search(blocks[0]) or "event-list-grid-description-content" in blocks[0]
            or any(block.count("event-list-grid-description-content") > 1 for block in blocks[1:])):
        raise ValueError("Unrecognised calendar structure")
    if len(blocks) == 1:
        if (clean(body) == "No Shows" and not HIDDEN.search(body)
                and re.search(r'<div class="[^"]*\bem-events-list\b[^"]*"[^>]*>\s*No Shows\s*</div>', body)
                and not re.search(r"<a\b", body, re.I)):
            return [], []
        raise ValueError("Missing calendar rows")
    rows, skipped = [], []
    for n, block in enumerate(blocks[1:], 1):
        try:
            if "event-list-grid-description-content" not in block:
                raise ValueError("Missing card content")
            card = one(r'^(.*?<div class="event-list-grid-button">.*?</div>)', block)
            rows.append(event(card, now))
        except ValueError:
            skipped.append(f"Event {n}: {clean(block)[:70]}")
    counts = Counter(r["event"] for r in rows)
    skipped.extend("Duplicate " + r["event"] for r in rows if counts[r["event"]] > 1)
    rows = [r for r in rows if counts[r["event"]] == 1]
    if not rows:
        raise ValueError("No verifiable events")
    return rows, skipped


def event_time(page, row):
    title = clean(one(r"<title>(.*?)</title>", page))
    block = one(r'(<div class="ticketing-date"[^>]*>.*?</div>)', page)
    raw, time = one(r"<h3>Date/Time</h3>\s*<p>(.*?)<br\s*/?>\s*<i>(.*?)</i>\s*</p>", block)
    if (HIDDEN.search(block) or plain(title) != plain(row["title"] + " – " + OWNER)
            or dates(clean(raw)) != (row["start_date"], row["end_date"])):
        raise ValueError("Event details disagree with calendar")
    return clean(time) or None


def event_address(page):
    blocks = re.findall(r'(<div class="ticketing-location"[^>]*>.*?</div>)', page, re.S)
    if len(blocks) != 1 or HIDDEN.search(blocks[0]):
        return None
    address = re.search(r"<h3>Location</h3>\s*<p>(.*?)</p>", blocks[0], re.S)
    if address:
        lines = [clean(line) for line in re.split(r"<br\s*/?>", address[1])]
        return ", ".join(line for line in lines if line) or None
    return None


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--state", choices=STATES, type=str.lower, help="Use the publisher's state listing")
    parser.add_argument("--search", help="Part of the event name or location")
    parser.add_argument("--date", help="YYYY-MM-DD, including both ends of a listed range")
    parser.add_argument("--event", help="Listed event slug, also read the published time")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER)
    try:
        args = parser.parse_args(argv)
        if args.date is not None and date.fromisoformat(args.date).isoformat() != args.date:
            raise ValueError("Use YYYY-MM-DD")
        query = plain(args.search.strip()) if args.search is not None else ""
        if args.search is not None and not query:
            raise ValueError("Enter a non-empty search")
        if args.event is not None and not re.fullmatch("[a-z0-9-]+", args.event):
            raise ValueError("Use the event slug from the list")
    except ValueError as exc:
        return error_envelope(2, str(exc), meta)
    url = URL + (args.state + "/" if args.state else "")
    meta = provenance(url, OWNER)
    try:
        rows, skipped = calendar(fetch(url), datetime.now(timezone.utc))
        matches = [r for r in rows if (not args.date or r["start_date"] <= args.date <= r["end_date"])
                   and (not args.event or r["event"] == args.event)
                   and (query in plain(r["title"]) or query in plain(r["location"]))]
        meta.update(notice=NOTICE, scope=args.state or "national", returned=0,
                    total=len(rows) + len(skipped), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)
        if not rows:
            meta["notice"] = "No shows listed. Future events unknown. " + NOTICE
            return result_envelope([], meta)
        if not matches:
            message = "No matching verified event. Coverage is limited to this listing."
            if skipped:
                message += " Check skipped events."
            return error_envelope(6 if skipped else 2, message, meta)
        if args.event:
            row, = matches
            meta["detail_url"] = row["url"]
            detail = fetch(row["url"])
            row["time_label"] = event_time(detail, row)
            row["address"] = event_address(detail)
        meta["returned"] = len(matches)
        return result_envelope(matches, meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Auslan Stage Left listing: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "events.", m["notice"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            span = row["start_date"] + (" to " + row["end_date"] if row["end_date"] != row["start_date"] else "")
            timing = (row["time_label"] or "time unknown") if "time_label" in row else ""
            past = {True: "date passed", False: "", None: "check local date"}[row["date_passed"]]
            print(span, timing, past, row["title"], row["location"], row["listing_label"] or "", row["url"])
            if row["access_note"]:
                print(" ", row["access_note"])
            if row.get("address"):
                print(" ", row["address"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
