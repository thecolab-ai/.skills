#!/usr/bin/env python3
"""Read one page of AusCycling's upcoming events with optional source filters."""
import argparse
from datetime import date, datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "auscycling.org.au"
URL = "https://" + HOST + "/events"
STATES = {
    "act": "Australian Capital Territory", "nat": "National", "nsw": "New South Wales",
    "new-zealand-": "New Zealand", "nt": "Northern Territory", "qld": "Queensland",
    "sa": "South Australia", "tas": "Tasmania", "vic": "Victoria", "wa": "Western Australia",
}
SPORTS = "road mountain-bike track bmx-racing gravel cyclo-cross bmx-freestyle esports para-cycling".split()
TYPES = ("event-calendar-26-27 state-championships come-and-try skills-clinic social-event "
         "recreation-participation schools international-competition national-championships "
         "national-series state-competition club-event").split()
LEVELS = "para junior masters elite".split()
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
NOTE = ("Printed calendar dates only. Local time zone, update date, start times and event status unknown. "
        "State is a source tag. The site gives no overall event count for multi-page lists.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(s):
    s = re.sub(r"<br\b[^>]*>", " ", s, flags=re.I)
    return " ".join(unescape(re.sub(r"<[^>]*>", "", s)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def slug(value):
    return plain(value.replace("/", " ")).replace(" ", "-")


def state_code(value):
    key = plain(value)
    if key == "nz":
        return "new-zealand-"
    return next((code for code, name in STATES.items() if key == plain(name)), key)


def address(page, filters):
    params = {"page": page} if page else {}
    params.update(filters)
    return URL + ("/?" + urlencode(params) if params else "")


def dates(label):
    # The source compresses ranges by omitting the first year and sometimes the second month.
    left, sep, right = label.partition(" – ")
    if sep and "," not in left:
        left += ", " + right.split(", ")[-1]
    if sep and right[0:1].isdigit():
        right = left.split()[0] + " " + right

    def parse(value):
        match = re.fullmatch(r"([A-Z][a-z]+) (\d{1,2}), (\d{4})", value)
        if not match:
            raise ValueError("Unrecognised date")
        return date(int(match[3]), MONTHS.index(match[1]) + 1, int(match[2]))

    start = parse(left)
    end = parse(right) if sep else start
    if end < start:
        raise ValueError("End before start")
    return start, end


def event_url(card):
    links = re.findall(r'href="(https://auscycling\.org\.au/events/[\w-]+)"', card)
    return links[0] if len(set(links)) == 1 else None


def event(card, filters, today):
    if re.search(r"<(?:s|strike|del)\b|line-through", card, re.I) or "\ufffd" in clean(card):
        raise ValueError("Unreadable or withdrawn event")
    title, = re.findall(r"<h3\b[^>]*>(.*?)</h3>", card, re.S)
    state, = re.findall(r'<span class="uppercase">([^<]*)</span>', card)
    stamp, = re.findall(r"<p>(.*?)</p>", card, re.S)
    label, _, kinds = clean(stamp).partition(" • ")
    sports = [v.strip() for v in kinds.split(",") if v.strip()]
    if not clean(title) or not label:
        raise ValueError("Missing event field")
    tags = [slug(s) for s in sports]
    if state != filters.get("state", state) or ("discipline" in filters and filters["discipline"] not in tags):
        raise ValueError("Unexpected filter result")
    warnings = []
    if not state.strip():
        state = None
        warnings.append("Unknown state")
    if not sports:
        warnings.append("Unknown discipline")
    try:
        start, end = dates(label)
        if end < today:
            warnings.append("Printed end date has passed in AWST")
        first, last = start.isoformat(), end.isoformat()
    except ValueError:
        first = last = None
        warnings.append("Invalid or conflicting range. Dates unknown.")
    summaries = re.findall(r'<p class="text-secondary(?: mt-1 line-clamp-2)?">(.*?)</p>', card, re.S)
    description = clean(summaries[0]) if len(summaries) == 1 else None
    return dict(title=clean(title), description=description or None, state=state, disciplines=sports, date_label=label,
                start_date=first, end_date=last, warnings=warnings,
                event_url=event_url(card))


def pagination(markup, page, filters):
    if not markup:
        if page != 1:
            raise ValueError("Requested page not confirmed")
        return 1
    nav, = re.findall(r'<nav aria-label="Pagination">(.*?)</nav>', markup, re.S)
    numbered = re.findall(r'<a\b([^>]*)>(\d+)</a>', nav)
    numbers = [int(n) for _, n in numbered]
    current = [int(n) for attrs, n in numbered if 'aria-current="page"' in attrs]
    if (current != [page] or numbers != sorted(set(numbers)) or numbers[0] != 1
            or any(f'href="{address(n, filters)}"' not in unescape(attrs) for (attrs, _), n in zip(numbered, numbers))):
        raise ValueError("Unconfirmed calendar page")
    last = numbers[-1]
    for name, target in [("Previous", max(page - 1, 1)), ("Next", min(page + 1, last))]:
        attrs, = [a for a, body in re.findall(r"<a\b([^>]*)>(.*?)</a>", nav, re.S) if f">{name} Page<" in body]
        if (f'aria-disabled="{str(page == target).lower()}"' not in attrs or
                f'href="{address(target, filters)}"' not in unescape(attrs)):
            raise ValueError("Calendar navigation changed")
    return last


def parse(source, page, filters, today):
    source = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", source, flags=re.I | re.S)
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", source, re.S)
    if "</html>" not in source or ">Upcoming<" not in main or ">Events</h1>" not in main:
        raise ValueError("Missing upcoming events calendar")
    for field in ("state", "discipline", "type", "level"):
        options, = re.findall(rf'<select [^>]*id="{field}"[^>]*>(.*?)</select>', main, re.S)
        if re.findall(r'<option value="([^"]*)" selected=""', options) != [filters.get(field, "")]:
            raise ValueError("Unconfirmed event filter")
    _, listing = main.split("Clear filters</a></li></ul>")
    if listing.strip() == "<p>No results found</p></div>":
        if (re.search(r"""rel\s*=\s*['"]next\b""", source, re.I)
                or re.search(r'class="divide-secondary|aria-label="Pagination"', main, re.I)):
            raise ValueError("Inconsistent empty calendar")
        if page > 1:
            raise Invalid("No results found on this page")
        return [], dict(page=1, pages=1, returned=0, page_total=0, total=0, paging_complete=True,
                        next_page=None, filters=filters, skipped=[], skipped_count=0, partial=False,
                        note="None listed. Check the organiser before travelling.")
    (body, nav), = re.findall(r'^<ul class="divide-secondary grid divide-y">(.*?)</ul>'
                              r'<div class="md:pt-18 flex justify-center pt-12">(.*?)</div></div>$', listing, re.S)
    pages = pagination(nav, page, filters)
    cards = re.findall(r"<li\b[^>]*>.*?</li>", body, re.S)
    if not cards or "".join(cards) != body or len(cards) != body.count("<li") or len(cards) != body.count("</li>"):
        raise ValueError("Truncated or changed event list")
    rows, skipped = [], []
    for pos, card in enumerate(cards, 1):
        try:
            rows.append(event(card, filters, today))
        except ValueError as exc:
            titles = re.findall(r"<h3\b[^>]*>(.*?)</h3>", card, re.S)
            skipped.append(dict(position=pos, title=clean(titles[0]) if titles else None,
                                event_url=event_url(card), reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable events")
    return rows, dict(page=page, pages=pages, returned=len(rows), page_total=len(cards),
                      total=len(cards) if pages == 1 else None, paging_complete=page == pages,
                      next_page=page + 1 if page < pages else None, filters=filters,
                      skipped=skipped, skipped_count=len(skipped),
                      partial=bool(skipped or any(r["warnings"] for r in rows)), note=NOTE)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, allowed_hosts={HOST}, timeout=15, max_bytes=900000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.rstrip("/") != requested.path.rstrip("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Unexpected redirect. Requested path or parameters changed.")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--state", type=state_code, choices=STATES, help="state code, full name or NZ")
    parser.add_argument("--discipline", type=slug, choices=SPORTS)
    parser.add_argument("--type", type=slug, choices=TYPES)
    parser.add_argument("--level", type=slug, choices=LEVELS)
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.page < 1:
            raise Invalid("Page numbers start at 1")
        filters = {k: v for k, v in (("discipline", args.discipline), ("state", args.state),
                                     ("type", args.type), ("level", args.level)) if v}
        url = address(args.page if args.page > 1 else None, filters)
        source = fetch(url)
        today = datetime.now(timezone(timedelta(hours=8))).date()
        rows, info = parse(source, args.page, filters, today)
        meta = provenance(url, "AusCycling", licence="© AusCycling or third parties. Personal use only.")
        meta.update(**info, latest_data=None, checked_date_awst=today.isoformat())
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, "AusCycling"))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Calendar unavailable. {exc}", provenance(url, "AusCycling"),
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify calendar. {exc}", provenance(url, "AusCycling"))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(m["source_url"], "retrieved", m["retrieved_at"])
        print("Page", m["page"], "of", m["pages"], "|", m["returned"], "of", m["page_total"], "on page.", m["note"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"], "See date and discipline warnings.")
        for row in data["results"]:
            print(row["date_label"], row["state"] or "state unknown", ", ".join(row["disciplines"]), row["title"],
                  row["event_url"] or "", *row["warnings"], sep=" | ")
            if row["description"]:
                print("  ", row["description"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
