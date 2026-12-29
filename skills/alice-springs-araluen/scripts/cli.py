#!/usr/bin/env python3
"""Read the Araluen Arts Centre grid or one listed event in Alice Springs."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
import time
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "araluenartscentre.nt.gov.au"
URL = f"https://{HOST}/whats-on"
OWNER = "Araluen Arts Centre"
ACST = timezone(timedelta(hours=9, minutes=30))
NOTICE = ("Grid dates omit years and may include past events or memberships. Read --event for full dates. "
          "Ranges do not establish daily sessions. Prices and offers may expire and fees may apply. "
          "Availability and unlisted conditions unknown.")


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


def search_text(text):
    """Treat title punctuation and the genre separator as word breaks."""
    return " ".join(re.sub(r"[?!:|/(),.\[\]]", " ", plain(text)).split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or repeated venue field")
    return matches[0]


def clean(value):
    text = html.unescape(re.sub(r"<[^>]*>", " ", value)).replace("\xad", "")
    if "\ufffd" in text:
        raise ValueError("Damaged venue text")
    return " ".join(text.split())


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=1_000_000, expect_json=False)
    if final != url:
        raise ValueError(f"Unexpected redirect from {url}")
    page = raw.decode("utf-8", "replace")
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    if ("</html>" not in page or one(r'<link rel="canonical" href="([^"]+)"', page) != url
            or re.search(r"""rel\s*=\s*['"]?next\b|class="[^"]*\bpager\b|load more""", page, re.I)):
        raise ValueError("Incomplete, paginated or mismatched page")
    if re.search(r"under maintenance|unable to load|temporarily unavailable|service unavailable|[?&]page=",
                 html.unescape(page), re.I):
        raise ValueError("Unavailable or paginated venue page")
    return page


def grid(page):
    card_marker = '<div class="event-grid">'
    wrappers = list(re.finditer(r'<div\b[^>]*\sclass="views-row views-row-(\d+)\b([^"]*)"[^>]*>', page))
    if 'class="view-empty"' in page:
        empty = re.search(
            r'<div class="view view-featured-events view-id-featured_events view-display-id-page_1 '
            r'grid-view view-dom-id-[a-f0-9]+">\s*<div class="view-empty">\s*'
            r'<p class="no-results">No event matching with your filters</p>\s*</div>\s*</div>', page)
        if (not empty or card_marker in page or wrappers or page.count("grid-view") != 1
                or page.count('class="view-empty"') != 1 or 'class="event-title"' in page
                or re.search(r"maintenance", page, re.I)):
            raise ValueError("Inconsistent empty event grid")
        return [], []
    if (not wrappers or page.count("grid-view") != 1 or page.count(card_marker) > len(wrappers)
            or any(w[1] != str(i) for i, w in enumerate(wrappers, 1))
            or [w for w in wrappers if "views-row-last" in w[2].split()] != wrappers[-1:]):
        raise ValueError("Incomplete event grid")
    rows, skipped, seen = [], [], set()
    for pos, wrapper in enumerate(wrappers, 1):
        end = wrappers[pos].start() if pos < len(wrappers) else len(page)
        card = page[wrapper.end():end]
        title = None
        link = re.search(r'<a href="/whats-on/([a-z0-9-]+)">', card)
        try:
            title = clean(one(r'<h3 class="event-title">(.*?)</h3>', card))
            if card.count(card_marker) != 1:
                raise ValueError("Unrecognised event card")
            genre = clean(one(r'<p class="event-genre">(.*?)</p>', card))
            slug = one(r'<p class="event-main-img">\s*<a href="/whats-on/([a-z0-9-]+)">', card)
            day = clean(one(r'<p class="event-date">(.*?)</p>', card))
            if not title or slug in seen or not re.fullmatch(r"\d{1,2} [A-Z][a-z]{2}(?: - \d{1,2} [A-Z][a-z]{2})?", day):
                raise ValueError("Duplicate or unreadable event")
            for label in day.split(" - "):
                datetime.strptime(label + " 2000", "%d %b %Y")
            seen.add(slug)
            rows.append(dict(title=title, genre=genre or None, day=day, slug=slug, url=URL + "/" + slug))
        except ValueError as exc:
            skipped.append(dict(position=pos, title=title, slug=link[1] if link else None, reason=str(exc)))
    if not rows:
        raise ValueError("No readable events")
    return rows, skipped


def field(page, name, heading):
    marker = f'field-name-field-event-{name} '
    if marker not in page:
        return None
    content = one(r'<div class="field ' + marker + r'[^"]*">\s*<h2 class="field-label">(.*?)</h2>\s*'
                  r'<div class="field-item">(.*?)</div>\s*</div>', page)
    if clean(content[0]) != heading or "<div" in content[1] or page.count(marker) != 1:
        raise ValueError(f"Unverified {heading} section")
    return content[1]


def lines(text):
    return [s for piece in re.split(r"<br\s*/?>|</(?:p|li|h[2-5]|tr)>", text or "", flags=re.I)
            if (s := clean(piece))] or None


def image_alt(image):
    alt = re.search(r"""\salt\s*=\s*(["'])(.*?)\1""", image[0], re.S | re.I)
    return " " + html.escape(html.unescape(alt[2])) + " " if alt else " "


def detail(page, row):
    if clean(one(r"<h1>(.*?)</h1>", page)) != row["title"]:
        raise ValueError("Detail heading differs from grid")
    dates = clean(field(page, "dates", "Dates") or "")
    labels = dates.split(" - ")
    days = [datetime.strptime(s, "%A %d %B %Y").date() for s in labels]
    short = " - ".join(day.strftime("%d %b") for day in days)
    if (len(days) > 2 or days != sorted(days) or short != row["day"]
            or any(d.strftime("%A") != s.split()[0] for d, s in zip(days, labels))):
        raise ValueError("Conflicting event dates")
    extra = field(page, "extra", "Extra information") or ""
    conditions = {}
    chunks = re.split(r"<h3[^>]*>(.*?)</h3>", extra, flags=re.S)
    preamble = lines(chunks[0])
    if preamble and preamble[0] == "Ticketing Policy":
        conditions["Ticketing Policy"] = preamble[1:] or None
    for heading, body in zip(chunks[1::2], chunks[2::2]):
        key = clean(heading)
        if key in {"Booking Fee", "Seating", "Payment", "Rating", "Ticketing Policy",
                   "Warning", "Warnings", "Accessibility", "Relaxed Performance", "Social Story"}:
            if key in conditions:
                raise ValueError("Repeated price or admission conditions")
            if key in {"Rating", "Accessibility"}:
                body = re.sub(r"<img\b[^>]*>", image_alt, body, flags=re.I)
            conditions[key] = lines(body)
    if "booking fee" in clean(extra).casefold() and not conditions.get("Booking Fee"):
        raise ValueError("Unverified booking fee")
    return dict(dates=dates, first_date=days[0].isoformat(), last_date=days[-1].isoformat(),
                ended=days[-1] < datetime.now(ACST).date(),
                times=lines(field(page, "times", "Times")), prices=lines(field(page, "prices", "Prices")),
                location=clean(field(page, "location", "Location") or "") or None, conditions=conditions)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--find", help="title or genre substring")
    group.add_argument("--event", help="exact slug from the grid")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER)
    try:
        args = parser.parse_args(argv)
        # Preserve literal substring searches such as "?" and "/" when all
        # characters would otherwise disappear as word separators.
        query = search_text(args.find)
        normalise = search_text if query else plain
        query = query or plain(args.find)
        if args.find is not None and not query:
            raise Invalid("Enter a nonblank search")
        if args.event is not None and not re.fullmatch("[a-z0-9-]+", args.event):
            raise Invalid("Enter an event slug from the grid")
        rows, skipped = grid(fetch(URL))
        results = [r for r in rows if (not args.event or r["slug"] == args.event)
                   and (not query or any(query in normalise(r[k]) for k in ("title", "genre")))]
        meta = provenance(URL, OWNER)
        meta.update(grid=URL, listed=len(rows) + len(skipped), returned=0, skipped=skipped,
                    partial=bool(skipped), skipped_count=len(skipped), paging_complete=True,
                    currency="AUD", timezone="Australia/Darwin", update_date=None, notice=NOTICE)
        if not rows:
            meta["notice"] += " No events listed. Programme and bookings unknown."
            return result_envelope([], meta)
        if not results:
            if skipped:
                raise ValueError("Unreadable events may match")
            raise Invalid("No matching events among readable grid entries")
        if args.event:
            row, = results
            meta["source_url"] = row["url"]
            time.sleep(10)
            row.update(detail(fetch(row["url"]), row))
            meta.update(provenance(row["url"], OWNER))
            meta["unknown_fields"] = [k for k in ("prices", "times", "location") if not row[k]]
        meta["returned"] = len(results)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify Araluen listing: {exc}", meta)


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
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"], "| update date unknown")
        print(m["returned"], "of", m["listed"], "listings | full grid read | ACST (UTC+09:30) | AUD")
        print(m["notice"])
        for row in data["results"]:
            print(row["title"], row["genre"] or "genre unknown", row["day"], row["slug"], row["url"], sep=" | ")
            if "dates" in row:
                print(row["dates"], "(ended)" if row["ended"] else "", row["location"] or "location unknown")
                for k, v in [("Times", row["times"]), ("Prices", row["prices"]), *row["conditions"].items()]:
                    print(k, *(v or ["unknown"]), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
