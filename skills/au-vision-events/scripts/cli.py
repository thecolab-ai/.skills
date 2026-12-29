#!/usr/bin/env python3
"""Read Vision Australia's public event calendar."""
import html
import unicodedata
import argparse
from datetime import date, datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Vision Australia"
HOST = "www.visionaustralia.org"
BASE = f"https://{HOST}"
PATH = "/services/staying-connected/events"
URL = BASE + PATH
IDENTIFIER = r"(\d{4}-\d{2}-\d{2})/([a-z0-9-]+)"
STATES = {"act", "nsw", "nt", "qld", "sa", "tas", "vic", "wa"}
NOTICE = ("Calendar dates, place labels and overall hours as printed. Assume venue local time "
          "including daylight saving where applicable. Online zone unknown unless stated. "
          "The description may give different dates, tour or performance times. Check the linked "
          "event for changes and restrictions. Update date and ticket availability unknown.")
HIDDEN = re.compile(r"""<(?:strike|s|del|template|script|style)\b|\shidden\b|line-through|display\s*:\s*none"""
                    r"""|visibility\s*:\s*(?:collapse|hidden)|aria-hidden\s*=\s*['"]?true|\ufffd""", re.I)


def same_page(url, other):
    requested, actual = urlsplit(url), urlsplit(other)
    return (actual.scheme == "https" and actual.hostname == HOST and actual.port in (None, 443)
            and actual.path.removesuffix("/") == requested.path.removesuffix("/")
            and parse_qs(actual.query, keep_blank_values=True) == parse_qs(requested.query, keep_blank_values=True))


def canonical_matches(page, url):
    links = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    return len(links) == 1 and same_page(url, links[0])


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if not same_page(url, final):
        raise ValueError("Redirect changed the requested page or parameters")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def clean(raw):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def one(pattern, text):
    item, = re.findall(pattern, text, re.S)
    return item


def fetch(url):
    page = fetch_text(url, allowed_hosts={HOST}, timeout=18, max_bytes=2000000)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if not canonical_matches(page, url.split("?")[0]) or "</html>" not in page:
        raise ValueError("Wrong or incomplete page")
    return page


def event(block, now):
    card = one(r"^(.*?</a>)", block)
    # The decorative badges are duplicated for screen readers.
    visible = card.replace('class="badge date" aria-hidden="true"', 'class="badge date"')
    visible = visible.replace('class="badge" aria-hidden="true"', 'class="badge"')
    if HIDDEN.search(visible):
        raise ValueError
    title = clean(one(r'<div title="([^"]+)" class="events-a-link badge-date-top">', card))
    if not title or clean(one(r'<span class="info-text">(.*?)</span>', card)) != "Read more about " + title:
        raise ValueError
    path = one(r'<a href="([^"]+)">', card)
    day, slug = one("^" + PATH + "/" + IDENTIFIER + "$", path)
    label = clean(one(r'<p class="sr-only">(.*?)</p>', card))
    if (clean(one(r'<span class="badge date"[^>]*><span>(.*?)</span>', card)) != label or
            datetime.strptime(label, "%d %b %Y").date().isoformat() != day):
        raise ValueError
    location, time = clean(one(r'<p class="event-state">(.*?)</p>', card)).rsplit(" - ", 1)
    start, end = time.split("-")
    for value in (start, end):
        datetime.strptime(value, "%I:%M%p")
    if not location:
        raise ValueError
    category = clean(one(r'<a href="[^"]+">(.*?)<span class="info-text">', card)) or None
    west, east = [(now + timedelta(hours=h)).date().isoformat() for h in (8, 11)]
    passed = True if day < west else False if day >= east else None
    warning = "Check state. Source prints Sydney, ACT." if "Sydney, ACT" in location else None
    return dict(event=day + "/" + slug, title=title, date=day, time=time, category=category,
                location=location, date_passed=passed, warning=warning, url=BASE + path)


def calendar(meta):
    now = datetime.now(timezone.utc)
    rows, skipped, conflicts = {}, [], set()
    offset = 0
    for page in range(40):
        url = URL + (f"?page={page}" if page else "")
        meta["page_url"] = url
        text = fetch(url)
        first, last, total = map(int, one(r"Displaying (\d+) - (\d+) of (\d+) results?\b", text))
        if first != offset + 1 or not first <= last <= total or total != meta.setdefault("total", total):
            raise ValueError("Calendar range or total changed during paging")
        links = re.findall(r'<a href="([^"]+)"[^>]*rel="next"', text)
        # The compact pager repeats the current page as "next" at the end.
        if total and last == total and set(links) == {f"?page={page}"}:
            links = []
        if set(links) != ({f"?page={page + 1}"} if last < total else set()):
            raise ValueError("Inconsistent next-page links")
        blocks = re.split(r'(?=<div\b[^>]*\bclass="[^"]*\bcol-lg-4 col-md-6 col-sm-6 col-12\b[^"]*")', text)[1:]
        if len(blocks) != last - offset:
            raise ValueError("Calendar card count disagrees with range")
        for pos, block in enumerate(blocks, first):
            try:
                row = event(block, now)
            except ValueError:
                skipped.append(f"Row {pos}: {clean(block.split('</a>')[0])[:72]}")
                continue
            key = row["event"]
            if key in rows:
                skipped.append(f"Row {pos} overlaps another listing: {key}")
                if rows[key] != row:
                    conflicts.add(key)
            else:
                rows[key] = row
        offset = last
        if last == total:
            break
    else:
        raise ValueError("Calendar exceeds 40-page limit")
    for key in sorted(conflicts):
        del rows[key]
        skipped.append("Conflicting listings for " + key)
    meta.update(pages=page + 1, paging_complete=True, partial=bool(skipped),
                skipped_count=len(skipped), skipped=skipped)
    if total and not rows:
        raise ValueError("No verifiable cards")
    return rows.values()


def matches_search(row, query, substring=False):
    fields = ("title", "location", "category")
    if substring:
        return any(query in plain(row[key]) for key in fields)
    # State codes double as common substrings, e.g. ACT in "tactile".
    if query in STATES:
        return query == plain(row["location"].split(",")[-1])
    return any(query in plain((row[key] or "").replace(",", " ")) for key in fields)


def panel(page, title):
    blocks = re.findall(r'(?:<div\b[^>]*>\s*)*<h[23][^>]* class="card-title">\s*'
                        + title + r'\s*</h[23]>.*?</div>', page, re.S)
    if blocks and (len(blocks) != 1 or HIDDEN.search(blocks[0])):
        raise ValueError("Ambiguous booking or registration panel")
    return clean(blocks[0]) if blocks else None


def detail(row, page):
    heading = one(r'<h1 id="skip-to-main-content">(.*?)</h1>', page)
    block = one(r"Event Details\s*</h2>(.*?)</ul>", page)
    day = clean(one(r'<span class="Date">Date:</span>(.*?)</p>', block))
    time = clean(one(r'<span class="Time">Time:</span>(.*?)</p>', block))
    address = clean(one(r'<span class="Location">Location:</span>(.*?)</p>', block))
    if (HIDDEN.search(heading + block) or clean(heading) != row["title"] or
            datetime.strptime(day, "%d %b %Y").date().isoformat() != row["date"] or
            time.replace(" ", "") != row["time"] or not address.endswith(row["location"])):
        raise ValueError("Details disagree with listing")
    row["address"] = address
    sections = re.findall(r'<section class="next-step">(.*?)</section>', page, re.S)
    section = sections[0] if sections else ""
    if HIDDEN.search(section):
        raise ValueError("Cannot verify visibility of event notes")
    audience = re.search(r'<h2>\s*Who is this for\?\s*</h2>\s*<p\b[^>]*>(.*?)</p>', section, re.S | re.I)
    row["audience_note"] = clean(audience[1]) if audience else None
    row["cost_notes"] = []
    notes = []
    for item in re.findall(r'<(?:li|p)\b[^>]*>(.*?)</(?:li|p)>', section, re.S):
        line = clean(item)
        if re.match(r"Cost\s*:", line, re.I):
            row["cost_notes"].append(line)
        if re.search(r"\d\s*[ap]\.?m\b|tactile tour|\bA[EWC][DS]T\b", line, re.I):
            notes.append(line)
            for month, number in re.findall(r"([A-Z][a-z]+) (\d{1,2})\b", line):
                try:
                    value = datetime.strptime(month + " " + number + " 2000", "%B %d %Y")
                except ValueError:
                    continue
                if row["date"][5:] != value.strftime("%m-%d"):
                    row["warning"] = "Description mentions a different date. Confirm directly."
    row["timing_notes"] = notes
    booking = panel(page, "Bookings")
    row["booking_note"] = (booking or "").removeprefix("Bookings").strip() or None
    row["registration_note"] = panel(page, "Register(?: now)?")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    search = parser.add_mutually_exclusive_group()
    search.add_argument("--search", help="Part of title, location or category, or a state code")
    search.add_argument("--substring", help="Search all fields as text, retaining commas and treating state codes as text")
    parser.add_argument("--date", help="Calendar date YYYY-MM-DD")
    parser.add_argument("--event", help="Listed YYYY-MM-DD/slug for address and booking notes")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="Copyright Vision Australia or its licensors")
    try:
        args = parser.parse_args(argv)
        if args.date is not None and date.fromisoformat(args.date).isoformat() != args.date:
            raise ValueError("Use YYYY-MM-DD")
        substring = args.substring is not None
        query = plain(args.substring if substring else (args.search or "").replace(",", " "))
        if (substring or args.search is not None) and not query:
            raise ValueError("Enter a non-empty search")
        if args.event is not None and not re.fullmatch(IDENTIFIER, args.event):
            raise ValueError("Use the event identifier from this listing")
    except ValueError as exc:
        return error_envelope(2, str(exc), meta)
    meta.update(notice=NOTICE, paging_complete=False)
    try:
        matches = [r for r in calendar(meta) if (not args.date or r["date"] == args.date)
                   and (not args.event or r["event"] == args.event)
                   and matches_search(r, query, substring)]
        if not matches:
            return error_envelope(6 if meta["partial"] else 2, "No matching verified listing. Check any skipped rows.", meta)
        if args.event:
            meta["detail_url"] = matches[0]["url"]
            detail(matches[0], fetch(meta["detail_url"]))
        meta["returned"] = len(matches)
        return result_envelope(matches, meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Vision Australia events: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "listings across", m["pages"], "pages.", m["notice"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            past = {True: "date passed", False: "", None: "check local date"}[row["date_passed"]]
            print(row["date"], row["time"], past, row["title"], row["location"], row["category"] or "")
            print(row["event"], row["url"], row["warning"] or "")
            if "address" in row:
                print(row["address"], *row["timing_notes"], *row["cost_notes"], sep="\n")
                for key in ("audience_note", "booking_note", "registration_note"):
                    if row[key]:
                        print(row[key])
                if not row["booking_note"] and not row["registration_note"]:
                    print("Booking note unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
