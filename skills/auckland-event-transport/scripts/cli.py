#!/usr/bin/env python3
"""Read Auckland Transport's event ticket travel notices."""
import argparse
from collections import Counter
from datetime import date, datetime
import html
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html
from nztime import NZ

URL = "https://at.govt.nz/bus-train-ferry/event-transport"
OWNER = "Auckland Transport"
LICENCE = "© Auckland Transport. Personal, non-commercial use only."
WARNING = ("AT event cards only. Check each link for travel windows, proof and exceptions. "
           "Listed date may be the start of a multi-day event. Times are event labels, not travel windows.")
DETAIL_PATH = re.compile(r'<a\b[^>]*\shref="(/bus-train-ferry/event-transport/[\w-]+)"')


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def normal(value):
    return plain(value)


def event(card, today):
    path, = DETAIL_PATH.findall(card)
    heading, = re.findall(r'<h3\b[^>]*>(.*?)</h3>', card, re.S)
    name = text(heading)
    fields = {}
    items = re.findall(r'<li\b[^>]*>(.*?)</li>', card, re.S)
    if not name or len(items) != len(re.findall(r'<li\b', card)):
        raise ValueError("Missing title or incomplete event details")
    for item in items:
        icon, = re.findall(r'xlink:href="#icon-([\w-]+)"', item)
        value = text(item)
        if icon in fields or not value:
            raise ValueError("Duplicate or empty card field")
        fields[icon] = value
    fare_icons = fields.keys() & {"ticket", "dollar-sign"}
    if (len(fare_icons) != 1 or fields.keys() - fare_icons - {"stadium"} != {"calendar", "clock", "location"}):
        raise ValueError("Missing or unexpected event fields")
    fare = fields[fare_icons.pop()]
    if not re.search(r'\b(?:travel|fares?|ticket)\b', fare, re.I):
        raise ValueError("Unrecognised travel notice")
    day = datetime.strptime(fields["calendar"], "%A %d %B %Y").date()
    if day.strftime("%A") != fields["calendar"].split()[0]:
        raise ValueError("Weekday and date disagree")
    years = re.findall(r'\b20\d\d\b', name)
    return dict(name=name, date=day.isoformat(), date_text=fields["calendar"], time=fields["clock"],
                venue=fields.get("stadium"), address=fields["location"], travel_notice=fare,
                listed_date_passed=day < today, title_year_conflict=bool(years and str(day.year) not in years),
                link="https://at.govt.nz" + path)


def parse(page, today):
    page = visible_html(page, keep_scripts=True)
    if ("</html>" not in page or "�" in page or "<title>Travel to major events in Auckland</title>" not in page
            or re.search(r"""rel\s*=\s*['"]?next\b|(?:[?&]|&amp;)page=\d""", page, re.I)):
        raise ValueError("Unexpected or incomplete event page")
    stamp, = re.findall(r'Last updated <time datetime="([^"]+)">([^<]+)</time>', page)
    updated = date.fromisoformat(stamp[0])
    if updated.strftime("%d/%m/%Y") != stamp[1] or updated > today:
        raise ValueError("Inconsistent or future page date")
    raw, = re.findall(r'createSearchBox\("event", (\[.*?\]), \d+\)', page)
    index = json.loads(raw)
    section, = re.findall(r'id="events"(.*?)id="venues"', page, re.S)
    cards = re.split(r'id="event-(\d+)"', section)
    if (not isinstance(index, list) or len(index) != len(cards) // 2
            or (not index and not re.fullmatch(r">\s*</div>\s*<div ", section))
            or len(index) != len(re.findall(r'<a\b', section)) or len(index) != section.count("</a>")):
        raise ValueError("Incomplete event index")
    if len(set(cards[1::2])) != len(index):
        raise ValueError("Duplicate event ID")
    # Only associate unambiguous guide links from the separate Venues tab.
    guides = {}
    venues = page.split('id="venues"', 1)[1]
    for block in re.split(r'id="venue-\d+"', venues)[1:]:
        anchor = block.partition("</a>")[0]
        paths = DETAIL_PATH.findall(anchor)
        headings = re.findall(r'<h3\b[^>]*>(.*?)</h3>', anchor, re.S)
        if len(headings) == 1:
            venue = plain(text(headings[0]))
            guides[venue] = ("https://at.govt.nz" + paths[0]
                             if venue and venue not in guides and len(paths) == 1 else None)

    # A card with invalid fields can still share another card's detail URL.
    links = Counter("https://at.govt.nz" + path for path in DETAIL_PATH.findall(section))
    rows, skipped = [], []
    for expected, key, block in zip(index, cards[1::2], cards[2::2], strict=True):
        if not isinstance(expected, dict) or expected.get("id") != key:
            raise ValueError("Event ID differs from search index")
        title = expected.get("title")
        try:
            row = event(block.split("</a>")[0], today)
            if links[row["link"]] != 1:
                raise ValueError("Duplicate event link")
            if not isinstance(title, str) or " ".join(title.split()) != row["name"]:
                raise ValueError("Event title differs from search index")
        except ValueError:
            skipped.append(f"{key} ({title.strip()})" if isinstance(title, str) else key)
            continue
        row["venue_guide"] = guides.get(plain(row["venue"])) if row["venue"] else None
        rows.append(row)
    if skipped and not rows:
        raise ValueError("No verifiable cards. Skipped " + str(len(skipped)) + " events: " + ", ".join(skipped))
    return rows, updated.isoformat(), skipped


def local_date():
    return datetime.now(NZ).date()


def fetch_page(url):
    body, _, final_url = nzfetch.fetch_bytes(url, allowed_hosts={"at.govt.nz"}, max_bytes=2_000_000, timeout=15)
    final = urlsplit(final_url)
    expected = urlsplit(url)
    if (final.scheme != "https" or final.netloc.lower() not in (expected.netloc, expected.netloc + ":443")
            or final.path.removesuffix("/") != expected.path or final.query):
        raise ValueError("Unexpected redirect away from the requested page")
    return body.decode("utf-8", "replace")


def run(argv):
    meta = provenance(URL, OWNER, licence=LICENCE)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="Part of an event name, address or venue")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = normal(" ".join((args.query or "").split()))
        if args.query is not None and not term:
            raise InputError("Enter a non-empty search term")
        page = fetch_page(URL)
        today = local_date()
        rows, updated, skipped = parse(page, today)
        if not rows and re.search(r"unavailable|unable to load|could not load|under maintenance", text(page), re.I):
            raise ValueError("Source unavailable")
        warning = WARNING
        if (today - date.fromisoformat(updated)).days > 90:
            warning = "Page over 90 days old. " + warning
        if not rows:
            warning += " No events listed. Transport arrangements unknown."
        elif not skipped and all(r["listed_date_passed"] for r in rows):
            warning = "All listed dates have passed. " + warning
        matches = [r for r in rows if any(term in normal(r[k] or "") for k in ("name", "venue", "address"))]
        if skipped:
            detail = f"Skipped {len(skipped)} event cards: " + ", ".join(skipped)
            if not matches:
                raise ValueError("An unreadable card may match. " + detail)
            warning += " Partial results. " + detail
        if rows and not matches:
            raise InputError("No matching AT event card")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=updated)
        meta.update(total=len(matches), listed=len(rows) + len(skipped), paging_complete=not skipped,
                    local_date=today.isoformat(), timezone="Pacific/Auckland", warning=warning)
        if skipped:
            meta.update(partial=True, skipped_count=len(skipped), skipped_events=skipped)
        return result_envelope(matches, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check event page format: {exc}", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
    else:
        print(LICENCE, URL)
        print(f'Updated {m["latest_data"]}, retrieved {m["retrieved_at"]}')
        print(f'{m["total"]} matches of {m["listed"]} on one page | Pacific/Auckland')
        print(m["warning"])
        for row in data["results"]:
            print(f'\n{row["name"]} | {row["date_text"]} | {row["time"]}')
            if row["listed_date_passed"]:
                print("Listed date has passed")
            if row["title_year_conflict"]:
                print("Title year conflicts with listed date")
            print(row["venue"] or "Venue unspecified", row["address"], sep=" | ")
            print(row["travel_notice"], row["link"], sep="\n")
            if row["venue_guide"]:
                print("Venue guide", row["venue_guide"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
