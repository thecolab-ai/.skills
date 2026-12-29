#!/usr/bin/env python3
"""Read Adelaide Entertainment Centre's event calendar by date or event title."""
import unicodedata
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

URL = "https://www.adelaideentertainmentcentre.com.au/events/"
OWNER = "Adelaide Entertainment Centre"
ZONE = "Australia/Adelaide"
NOTICE = ("Venue calendar dates only. Daily sessions, current availability and calendar update time unknown. "
          "Rooms come from the listing unless a detail label is supplied. Check the linked event for changes.")


class Invalid(Exception):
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


def title_key(text):
    # Only the standalone conjunction is interchangeable with an ampersand.
    return " ".join(re.sub(r"\band\b|&", " & ", plain(text).replace(".", "")).split())


def fetch_page(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=["www.adelaideentertainmentcentre.com.au"],
                                       timeout=12, max_bytes=1500000, expect_json=False)
    if final != url:
        raise ValueError("Unexpected venue redirect")
    return raw.decode("utf-8", "replace")


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or repeated event field")
    return matches[0]


def day(text):
    d = datetime.strptime(text, "%a %d %b %Y").date()
    if d.strftime("%a") != text.split()[0]:
        raise ValueError("Inconsistent weekday")
    return d.isoformat()


def event(card):
    url, title = one(r'<h6 class="card-title">\s*<a href="(https://www\.adelaideentertainmentcentre\.com\.au/events/[a-z0-9-]+/)">([^<]+)</a>\s*</h6>', card)
    title = " ".join(html.unescape(title).split())
    label = " ".join(html.unescape(one(r'<p class="card-subtitle">([^<]+)</p>', card)).split())
    if not title or "\ufffd" in title:
        raise ValueError("Missing or unreadable title")
    room = None
    dates, _, tail = label.rpartition(" ")
    if tail in ("ARENA", "THEATRE"):
        room = tail.title()
    else:
        dates = label
    first, _, last = dates.partition(" — ")
    start, end = day(first), day(last or first)
    if start > end:
        raise ValueError("Reversed date range")
    return dict(title=title, first_date=start, last_date=end, room=room, listing_label=label, url=url)


def fill_room(row):
    """Only trust a single-day detail header for this event and date."""
    page = fetch_page(row["url"])
    page = visible_html(page)
    main = one(r"<main>(.*?)</main>", page)
    title = one(r'<h1 class="mb-0">([^<]+)</h1>', main)
    if "</html>" not in page or plain(title) != plain(row["title"]):
        raise ValueError("Event detail title or page incomplete")
    label = one(r'<p class="wp-block-paragraph">([^<]+ (?:Arena|Theatre))</p>', main)
    label = " ".join(html.unescape(label).split())
    match = re.fullmatch(r"(.+?)\s*-\s*(?:0?[1-9]|1[0-2]):[0-5][0-9](?:am|pm) (Arena|Theatre)", label)
    when = date.fromisoformat(row["first_date"])
    if not match or match[1] != f"{when:%A} {when.day} {when:%B %Y}":
        raise ValueError("Event detail date unverified")
    row.update(room=match[2], detail_label=label, room_source_url=row["url"])


def parse(page, today):
    page = visible_html(page)
    main = one(r"<main>(.*?)</main>", page)
    if ("</html>" not in page or 'id="post-loop"' not in main or "event-items" not in main
            or re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next\b|class=['"][^'"]*(?:pagination|page-numbers)|load[ -]more""", page, re.I)):
        raise ValueError("Incomplete or paginated venue calendar")
    marker = '<div class="card post-card full-width-image is-link">'
    cards = main.split('class="col-6 col-md-3 d-flex align-items-stretch"')[1:]
    if not cards or main.count(marker) > len(cards):
        raise ValueError("Unverified event card count")
    rows, skipped, seen = [], [], set()
    for pos, card in enumerate(cards, 1):
        try:
            if card.count(marker) != 1:
                raise ValueError("Missing or repeated event card")
            row = event(card)
            key = row["url"], row["first_date"]
            if key in seen:
                raise ValueError("Duplicate event")
            seen.add(key)
            rows.append(row)
        except ValueError as exc:
            title = re.search(r'<h6 class="card-title">(.*?)</h6>', card, re.S)
            text = html.unescape(re.sub("<[^>]+>", "", title[1])).strip() if title else None
            skipped.append(dict(position=pos, title=text, reason=str(exc)))
    if not rows or all(r["last_date"] < today.isoformat() for r in rows):
        raise ValueError("No verifiable remaining dates")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--date", help="Adelaide calendar date YYYY-MM-DD, including multi-day spans")
    parser.add_argument("--find", help="case-insensitive substring in event title")
    parser.add_argument("--room", type=lambda value: plain(value).title(), choices=("Arena", "Theatre"))
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER)
    try:
        args = parser.parse_args(argv)
        if args.date is not None:
            try:
                if date.fromisoformat(args.date).isoformat() != args.date:
                    raise ValueError
            except ValueError:
                raise Invalid("Choose a calendar date YYYY-MM-DD")
        if args.find is not None and not plain(args.find):
            raise Invalid("Enter a nonblank search term")
        zone = ZoneInfo(ZONE)
        page = fetch_page(URL)
        today = datetime.now(zone).date()
        rows, skipped = parse(page, today)
        term = title_key(args.find or "")
        matches = [r for r in rows if (not args.date or r["first_date"] <= args.date <= r["last_date"])
                   and (not args.find or plain(args.find) in plain(r["title"])
                        or (term and term in title_key(r["title"])))]
        results = []
        tried_detail = False
        for r in matches:
            if not tried_detail and not r["room"] and r["first_date"] == r["last_date"]:
                tried_detail = True
                try:
                    fill_room(r)
                except (ValueError, nzfetch.FetchError) as exc:
                    r["room_warning"] = f"Room unverified on linked event: {exc}"
            if args.room and r["room"] is None:
                skipped.append(dict(title=r["title"], url=r["url"], reason=r.get("room_warning", "Room not listed")))
            elif not args.room or r["room"] == args.room:
                results.append(r)
        meta = provenance(URL, OWNER)
        meta.update(timezone=ZONE, listed=len(rows) + sum("position" in item for item in skipped),
                    returned=len(results), paging_complete=True, partial=bool(skipped), skipped=skipped,
                    skipped_count=len(skipped), notice=NOTICE, update_date=None)
        if not results and skipped:
            return error_envelope(6, "Missing event details may affect the match", meta)
        elif not results:
            raise Invalid("No matching events among readable listings. Dates beyond this page are unknown.")
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Adelaide time zone data required", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error: {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify venue listings: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        if m.get("partial"):
            print("Partial, skipped", m["skipped_count"], *m["skipped"], file=sys.stderr if "error" in data else sys.stdout)
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
            return data["error"]["code"]
        print(OWNER, URL, "retrieved", m["retrieved_at"], "| update date unknown")
        print(m["returned"], "of", m["listed"], "events | full page read |", ZONE)
        print(m["notice"])
        for row in data["results"]:
            print(row["title"], row["room"] or "Room unknown", row["first_date"], "through", row["last_date"], row["url"], sep=" | ")
            if "detail_label" in row or "room_warning" in row:
                print("  ", row.get("detail_label") or row["room_warning"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
