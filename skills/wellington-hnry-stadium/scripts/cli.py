#!/usr/bin/env python3
"""Read Hnry Stadium calendar entries and the venue's Key timings."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

HOST = "www.hnrystadium.co.nz"
BASE = "https://www.hnrystadium.co.nz"
INDEX = BASE + "/events"
OWNER = "Wellington Regional Stadium Trust"
TERMS = "Personal reference only. " + BASE + "/terms-and-conditions"
NOTE = "Visible calendar only. Listing dates omit the year. Use --event for dated details. Changes possible."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    data, _, final = nzfetch.fetch_bytes(url, timeout=10, allowed_hosts=[HOST], max_bytes=1_000_000)
    if final != url or b"</html>" not in data:
        raise ValueError("Unexpected redirect or incomplete stadium page")
    return data.decode("utf-8")


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).replace("\u200d", "").split())


def date_parts(text):
    return [clean(v) for v in re.findall(r'<div class="event-date(?: [^"]*)?">([^<]+)</div>', text)]


def calendar(page):
    cards = page.split('<div class="hero-event-div">')[1:]
    if (not cards or len(cards) != page.count('class="event-title"')
            or re.search(r'w-pagination-next|rel="next"|>Load more<', page, re.I)):
        raise ValueError("Empty, changed or paginated calendar")
    events = {}
    for card in cards:
        first, end, _ = card.partition("</h4>")
        match = re.search(r'<a href="/event/([a-z0-9-]+)" class="hero-event-details w-inline-block">'
                          r'<h4 class="event-title">([^<]+)$', first)
        parts = date_parts(first)
        if not end or not match or not clean(match[2]) or len(parts) not in (2, 4):
            raise ValueError("Incomplete event card")
        slug, title = match[1], clean(match[2])
        label = " ".join(parts)
        if not re.fullmatch(r"\d{1,2}( - \d{1,2})? [A-Za-z]+", label):
            raise ValueError("Changed listing date")
        row = dict(id=slug, title=title, listed_date=label, url=BASE + "/event/" + slug)
        if events.setdefault(slug, row) != row:
            raise ValueError("Conflicting calendar entries")
    return events


def details(page, event, today):
    titles = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if len(titles) != 1 or clean(titles[0]) != event["title"]:
        raise ValueError("Event title differs from calendar")
    parts = date_parts(page.split("</h1>", 1)[1])
    if len(parts) not in (3, 6) or (len(parts) == 6 and parts[2] != "-"):
        raise ValueError("Missing or unexpected event date")
    label = " ".join(parts)
    short = f"{parts[1]} - {parts[4]}" if len(parts) == 6 else parts[1]
    if short + " " + parts[-1].split()[0] != event["listed_date"]:
        raise ValueError("Event date differs from calendar")

    def read_day(weekday, day):
        stamp = datetime.strptime(f"{day} {parts[-1]}", "%d %B %Y").date()
        if weekday != stamp.strftime("%A"):
            raise ValueError("Inconsistent weekday on event page")
        return stamp

    start, end = read_day(*parts[:2]), read_day(*parts[-3:-1])
    if start > end or end < today:
        raise ValueError("Reversed or expired event dates")
    timings = []
    sections = re.split(r"<h4>Key timings</h4>", page, flags=re.I)
    if len(sections) > 2:
        raise ValueError("Ambiguous Key timings")
    if len(sections) == 2:
        answer = sections[1].split("<h4", 1)[0]
        block = re.search(r'<div class="rich-text-block w-richtext">(.*?)</div>', answer, re.S)
        if not block or "<div" in block[1]:
            raise ValueError("Incomplete Key timings")
        lines = re.split(r"</(?:p|li|h[1-6])>|<br\s*/?>", block[1])
        timings = [clean(line) for line in lines if clean(line)]
    return dict(event, full_date=label, start_date=start.isoformat(), end_date=end.isoformat(),
                key_timings=timings or None)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    url = INDEX
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--search", help="title substring")
    group.add_argument("--event", help="exact event ID from calendar")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.event is not None and not re.fullmatch("[a-z0-9-]+", args.event):
            raise Invalid("Use the event ID from the calendar")
        if args.search is not None and not args.search.strip():
            raise Invalid("Enter a title substring")
        events = calendar(fetch(INDEX))
        if args.event:
            if args.event not in events:
                raise Invalid("Unknown event ID in the visible stadium calendar")
            event = events[args.event]
            url = event["url"]
            rows = [details(fetch(url), event, datetime.now(NZ).date())]
        else:
            term = (args.search or "").strip().casefold()
            rows = [r for r in events.values() if term in r["title"].casefold()]
            if not rows:
                raise Invalid("No matching title in the visible stadium calendar")
        meta = provenance(url, OWNER, licence=TERMS)
        meta.update(calendar_url=INDEX, listed=len(events), matches=len(rows), paging_complete=True,
                    partial=True, update_date=None, timezone="Pacific/Auckland",
                    warning="Venue timings may change. Missing timings are unknown." if args.event else NOTE)
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = ("network error: " if code in (4, 5) else "") + str(exc)
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"Hnry Stadium | {url} | retrieved {meta['retrieved_at']}")
        print(f"{len(rows)} matches, {len(events)} calendar listings | Wellington NZ | {meta['warning']}")
        for row in rows:
            print(f"{row.get('full_date', row['listed_date'])}  {row['title']}  [{row['id']}]\n  {row['url']}")
            if args.event:
                print(*(row["key_timings"] or ["Key timings unknown"]), sep="\n")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
