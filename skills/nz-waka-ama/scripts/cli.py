#!/usr/bin/env python3
"""Look up New Zealand waka ama events and published entry deadlines."""
import html, re, unicodedata
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "Waka Ama Aotearoa NZ Inc"
CALENDAR = "https://wakaama.co.nz/racecalendar"
NOTE = ("Published calendar only. Dates are as printed. Deadline time zone, update date, "
        "cancellations and current entry availability unknown. Check the event page.")
OPTIONS = dict(allowed_hosts=["wakaama.co.nz"], timeout=14, max_bytes=1500000)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source or search")
    return body.decode("utf-8", "replace")


def paged(page):
    # rel is a space-separated list. Attribute values may also be unquoted.
    for attr, value in re.findall(r"""\s(rel|class)\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I):
        tokens = value.strip("\"'").lower().split()
        if attr.lower() == "rel":
            if "next" in tokens:
                return True
        elif any(token.startswith("pagination") or token == "pager" for token in tokens):
            return True
    return bool(re.search(r">\s*Load more\b", page, re.I))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def matches(text, term):
    # The race calendar uses Karaapiro and the councils use Karāpiro.
    value = plain(text)
    return term in value or term.replace("karaapiro", "karapiro") in value.replace("karaapiro", "karapiro")


def clean(text):
    return " ".join(html.unescape(re.sub(r"<!--.*?-->|<[^>]*>", " ", text, flags=re.S)).split())


def one(pattern, text):
    result, = re.findall(pattern, text, re.S)
    return clean(result)


def check(page, listing=False):
    if ('</html>' not in page or (not listing and "\ufffd" in page) or paged(page) or 'class="devmode' in page):
        raise ValueError("Incomplete, paged or unexpected calendar page")


def struck(markup):
    return re.search(r"<(?:del|s|strike)\b|<[^>]*\bline-through\b", markup, re.I)


def event_card(key, card, header, today):
    month, year = header.split()
    day = one(r'events__item--day">(\d{1,2})</div>', card)
    stamp = one(r'events__item--month">([A-Za-z]+)</div>', card)
    title = one(r'events__item--heading">(.*?)</h4>', card)
    venue = one(r'fa-map-marker"></i>\s*<p>(.*?)</p>', card)
    route = one(r'fa-route"></i>\s*<p>(.*?)</p>', card)
    text = " ".join(v for v in (day, stamp, title, venue, route) if v)
    if struck(card) or "\ufffd" in card or not title or stamp != month or not clean(card).startswith(text):
        raise ValueError("Event fields disagree")
    badge = clean(card)[len(text):].strip()
    start = datetime.strptime(f"{day} {month} {year}", "%d %b %Y").date()
    return dict(event_id=key, start_date=start.isoformat(), title=title, venue=venue or None,
                distance_or_type=route or None, additional_label=badge or None,
                start_date_passed=start < today, url=f"{CALENDAR}/lookup/{key}")


def listings(page, today, unverified=None, skipped=None):
    check(page, listing=True)
    if f"<title>Events - {OWNER}</title>" not in page or "Copy to your Calendar" not in page:
        raise ValueError("Missing calendar boundaries")
    blocks = re.split(r'<h3 class="mt-5 pt-3"><strong>([A-Z][a-z]{2} \d{4})</strong></h3>', page)
    if (len(blocks) == 1 or len(blocks) // 2 != page.count('class="mt-5 pt-3"')
            or "racecalendar/lookup/" in blocks[0]):
        raise ValueError("Missing or incomplete calendar months")
    rows = []
    anchors = re.compile(r'<a\b([^>]*)>(.*?)</a>', re.S)
    last_month = ""
    seen = set()
    for header, body in zip(blocks[1::2], blocks[2::2]):
        month = datetime.strptime(header, "%b %Y").strftime("%Y-%m")
        if month <= last_month:
            raise ValueError("Unexpected calendar month order")
        last_month = month
        section, _, footer = body.partition("<!-- COACHING COURSES -->")
        if "racecalendar/lookup/" in footer or 'events__item--heading' in footer:
            raise ValueError("Unexpected event outside calendar")
        cards = anchors.findall(section)
        if (len(cards) != len(re.findall(r"<a\b", section))
                or not re.fullmatch(r"\s*(?:</div>|Copy to your Calendar\s*</html>)?\s*", anchors.sub("", section))):
            raise ValueError("Unexpected content in " + header)
        if not cards:
            if unverified is None:
                raise ValueError("No verifiable events for " + header)
            unverified.append(month)
            continue
        for pos, (attrs, card) in enumerate(cards, 1):
            if 'class="events__item' not in attrs and 'racecalendar/lookup/' not in attrs:
                raise ValueError("Unexpected link in " + header)
            match = re.fullmatch(r'\s*href="https://wakaama\.co\.nz/racecalendar/lookup/([0-9]+)"\s+'
                                 r'class="events__item[^"]*"\s*', attrs)
            key = match[1] if match else None
            try:
                if not key or key in seen:
                    raise ValueError("Invalid or repeated event link")
                row = event_card(key, card, header, today)
                if rows and rows[-1]["start_date"] > row["start_date"]:
                    raise ValueError("Unexpected event order")
            except ValueError:
                if skipped is None:
                    raise
                skipped.append(f"{header} card {pos} ({key or 'unknown ID'}): {clean(card)[:125] or 'unnamed'}")
                continue
            seen.add(key)
            rows.append(row)
    if not rows and (skipped or not unverified):
        raise ValueError("No verifiable calendar events")
    return rows


def printed_date(text, pattern):
    text = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", text)
    value = datetime.strptime(text, pattern)
    if value.strftime("%a") != text[:3]:
        raise ValueError("Conflicting printed weekday")
    return value.date()


def details(page, row):
    check(page)
    title = one(r'<h1 class="event-lookup__title">(.*?)</h1>', page)
    fields = re.findall(r'<p class="event-lookup__card--title">(.*?)</p>\s*'
                        r'<p class="event-lookup__card--value">(.*?)</p>', page, re.S)
    if (title != row["title"] or any(struck(k + v) for k, v in fields)
            or [clean(k) for k, _ in fields[:3]] != ["Venue:", "Date:", "Distance:"]):
        raise ValueError("Unexpected event page or fields")
    venue, dates, route = [clean(v) or None for _, v in fields[:3]]
    if not dates or venue != row["venue"] or route != row["distance_or_type"]:
        raise ValueError("Conflicting event details")
    host = None
    if len(fields) > 3:
        if len(fields) != 4 or clean(fields[3][0]) != "Host:":
            raise ValueError("Unexpected event field")
        host = clean(fields[3][1]) or None
    parts = dates.split(" - ")
    first = parts[0] + (" " + dates[-4:] if len(parts) == 2 else "")
    start = printed_date(first, "%a %d %b %Y")
    end = printed_date(parts[-1], "%a %d %b %Y")
    if len(parts) > 2 or start.isoformat() != row["start_date"] or start > end:
        raise ValueError("Conflicting event dates")
    deadlines = {}
    sections = re.split(r"Online\s+Entries\s*</h2>", page, flags=re.I)
    if len(sections) > 1:
        _, section = sections
        section, end_tag, _ = section.partition("</div>")
        lists = re.compile(r"<ul\b[^>]*>(.*?)</ul>", re.S)
        if not end_tag or lists.sub("", section).strip() or struck(section):
            raise ValueError("Unrecognised online entries section")
        block = "\n".join(lists.findall(section))
        items = re.compile(r"<li\b[^>]*>(.*?)</li>", re.S)
        if items.sub("", block).strip():
            raise ValueError("Unrecognised online entries list")
        for item in items.findall(block):
            if (re.fullmatch(r"\s*<a\b[^>]*>.*?</a>\s*", item, re.S)
                    and not re.search(r"\b(?:Open|Close)\s*:", clean(item))):
                continue
            key, value = clean(item).split(": ", 1)
            if key not in ("Entries Close", "Roster Close", "Entries Open") or key in deadlines:
                raise ValueError("Changed deadline label")
            printed_date(value, "%a, %d %b %Y at %I:%M%p")
            deadlines[key] = value
        if not deadlines and re.search(r"\b(?:Open|Close)\b", clean(block)):
            raise ValueError("Unreadable entry deadline")
    warning = None
    if re.search(r"cancel|postpon|reschedul", clean(page), re.I):
        warning = "Possible cancellation or date change mentioned. Check original."
    return dict(row, host=host, date_label=dates, end_date=end.isoformat(), online_deadlines=deadlines or None,
                change_warning=warning)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="Start month YYYY-MM")
    parser.add_argument("--search", help="Venue, event name or distance/type substring")
    parser.add_argument("--event", help="ID from listing for host, dates and online deadlines")
    parser.add_argument("--json", action="store_true")
    url = CALENDAR
    skipped = []
    try:
        args = parser.parse_args(argv)
        if args.event is not None and (not args.event.isascii() or not args.event.isdigit()
                                      or args.month is not None or args.search is not None):
            raise Invalid("Use a numeric --event alone")
        if args.month is not None and not re.fullmatch(r"[1-9]\d{3}-(?:0[1-9]|1[0-2])", args.month):
            raise Invalid("Use YYYY-MM")
        term = plain((args.search or "").strip())
        if args.search is not None and not term:
            raise Invalid("Supply nonblank search text")
        unverified = []
        listed = listings(fetch_text(url, **OPTIONS), datetime.now(NZ).date(), unverified, skipped)
        rows = [r for r in listed if (not args.event or r["event_id"] == args.event)
                and (not args.month or r["start_date"][:7] == args.month)
                and (not term or any(matches(r[k], term) for k in ("title", "venue", "distance_or_type")))]
        verified_empty = not skipped and (args.month in unverified if args.month else not listed)
        if not rows and not verified_empty:
            missing_month = args.month and not any(r["start_date"][:7] == args.month for r in listed)
            if skipped or missing_month or (unverified and not args.month):
                raise ValueError("Cannot verify a match with missing or unreadable calendar records")
            raise Invalid("No matching calendar listing")
        if args.event and rows:
            url = rows[0]["url"]
            rows = [details(fetch_text(url, **OPTIONS), rows[0])]
        meta = provenance(url, OWNER)
        meta.update(calendar=CALENDAR, listed=len(listed), returned=len(rows), paging_complete=True,
                    latest_data=None, partial=True, warning=NOTE, date_context="Pacific/Auckland")
        if unverified:
            meta["warning"] += " No events listed for " + ", ".join(unverified) + ". Coverage unknown."
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify waka ama calendar: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    result["meta"].update(skipped_count=len(skipped), skipped=skipped)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {url} | retrieved {meta['retrieved_at']} | {len(rows)}/{len(listed)} | NZ dates")
        print(meta["warning"])
        for issue in skipped:
            print("Partial. Skipped", issue)
        for r in rows:
            print(r["event_id"], r.get("date_label", "Starts " + r["start_date"]), r["title"],
                  r["venue"] or "venue unknown", r["distance_or_type"] or "type unknown", sep=" | ")
            print(r["url"], r["additional_label"] or "", "Start date passed" if r["start_date_passed"] else "")
            if args.event:
                print("Host", r["host"] or "unknown")
                for key, value in (r["online_deadlines"] or {"Online deadlines": "unknown"}).items():
                    print(key, value)
                if r["change_warning"]:
                    print(r["change_warning"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
