#!/usr/bin/env python3
"""Read championship series cards from AusTriathlon."""
import html
import unicodedata
import argparse
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.triathlon.org.au"
NATIONAL = "https://" + HOST + "/aus-championships/"
STATES = "https://" + HOST + "/events/state-championships/"
SERIES = ("national", "act", "nt", "qld", "sa", "tas", "vic")
COUNTS = "zero one two three four five six seven eight nine ten eleven twelve".split()
NOTE = ("Published series, including past races. Venue-local dates. No start times or live status. "
        "Organisers may change dates, distances or cancel races. Page modification is not confirmation.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def same_page(url, other):
    requested, actual = urlsplit(url), urlsplit(other)
    return (actual.scheme == "https" and actual.hostname == HOST and actual.port in (None, 443)
            and actual.path.removesuffix("/") == requested.path.removesuffix("/")
            and not actual.query)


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


def clean(text):
    return " ".join(unescape(re.sub("<[^>]+>", " ", text)).split())


def section(page, series):
    if series == "national":
        heading, = re.findall(r"<h2>(\d{4}) AGE GROUP</h2>", page)
        return heading, {int(heading)}, None, page

    pattern = (r"<p[^>]*>[^<]*?across the ([A-Z]+) Championship Series[^<]*?(\w+) championship events"
               r"[^<]*?(\d\d)/(\d\d) (?:season|series)\.</p>")
    headers = list(re.finditer(pattern, page))
    keys = [m[1].lower() for m in headers]
    if sorted(keys) != sorted(SERIES[1:]) or "<article>" in page[:headers[0].start()]:
        raise ValueError("Changed state series headings")
    idx = keys.index(series)
    match = headers[idx]
    count = int(match[2]) if match[2].isdigit() else COUNTS.index(match[2].lower())
    start, end = 2000 + int(match[3]), 2000 + int(match[4])
    if end != start + 1:
        raise ValueError("Unrecognised season years")
    stop = headers[idx + 1].start() if idx + 1 < len(headers) else len(page)
    return match[3] + "/" + match[4], {start, end}, count, page[match.end():stop]


def race(card, years):
    if card.count('class="event-date"') != 1 or "\ufffd" in unescape(card):
        raise ValueError("Missing or damaged race card fields")
    values = []
    for field in ("day", "month", "year"):
        value, = re.findall(fr'<span class="{field}"[^>]*>([^<]*)</span>', card)
        values.append(clean(value))
    day, month, year = values
    label = " ".join((day, month, year)).replace("  ", " ")
    if int(year) not in years:
        raise ValueError("Outside published series years")
    date = None
    if day.upper() not in ("TBC", "TBA"):
        for fmt in ("%d %b %Y", "%d %B %Y"):
            try:
                date = datetime.strptime(label, fmt).date().isoformat()
                break
            except ValueError:
                continue
        if not date:
            raise ValueError("Invalid race date")
    (kind, details), = re.findall(r'<h4 class="entry-title"[^>]*>(.*?)</h4>(.*?)</div>', card, re.S)
    if not clean(kind) or not clean(details):
        raise ValueError("Missing discipline or event details")
    return dict(date=date, date_label=label, discipline=clean(kind), details=clean(details))


def parse(page, series, today):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    url = NATIONAL if series == "national" else STATES
    outside_cards = re.sub(r"<article>.*?</article>", "", page, flags=re.S)
    if (not canonical_matches(page, url) or "</html>" not in page or "\ufffd" in outside_cards
            or 'class="event-date"' in outside_cards
            or re.search(r'rel=["\x27]next|class="pagination|>\s*Load more', page, re.I)):
        raise ValueError("Wrong, incomplete or paged calendar")
    modified, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    stamp = datetime.fromisoformat(modified.replace("Z", "+00:00"))
    if not stamp.tzinfo or stamp.date() > today:
        raise ValueError("Invalid page timestamp")
    season, years, count, block = section(page, series)
    note = NOTE + (" Published series years have passed." if max(years) < today.year else "")
    cards = re.findall(r"<article>(.*?)</article>", block, re.S)
    if not cards:
        raise ValueError("Unverified championship listing")
    if len(cards) != block.count("<article>"):
        raise ValueError("Missing or incomplete race cards")
    rows, skipped = [], []
    for position, card in enumerate(cards, 1):
        try:
            row = race(card, years)
            rows.append(row)
        except ValueError as exc:
            skipped.append(dict(card=position, label=clean(card)[:180], reason=str(exc)))
    if not rows:
        raise ValueError("No verifiable championship cards")
    conflict = count is not None and count != len(cards)
    out_of_order = [r["date"] for r in rows if r["date"]]
    out_of_order = out_of_order != sorted(out_of_order)
    # This applies to the series, even where individual national cards carry no label.
    statement = "Every Australian Championship event is also a World Championship Qualifying Event"
    qualification = None
    if series == "national":
        intro = block.split(f"<h2>{season} AGE GROUP</h2>", 1)[1].split("<article>", 1)[0]
        intro = re.sub(r"<(script|style|template)\b.*?</\1>", "", intro, flags=re.I | re.S)
        # Match the published sentence, not a quotation, negation or exception.
        if re.search(r"(?:^|[.!?] )" + re.escape(statement) + r"(?:$|\.|, giving eligible athletes )", clean(intro)):
            qualification = statement
    return rows, dict(note=note, series_qualification=qualification, latest_data=modified,
                      series=series, season=season, total=len(cards), stated_count=count,
                      count_conflict=conflict, dates_out_of_order=out_of_order, skipped_count=len(skipped),
                      skipped=skipped, paging_complete=True, partial=bool(skipped) or conflict or out_of_order)


def matches(row, term):
    discipline = plain(row["discipline"])
    # National titles often include “Distance” where state titles omit it.
    combined = discipline + " " + plain(row["details"])
    if re.fullmatch(r"(sprint|standard|long)( distance)? (triathlon|duathlon|aquathlon|aquabike)", term):
        return bool(re.search(r"\b" + term.replace(" distance ", " ") + r"\b",
                              combined.replace(" distance ", " ")))
    return term in combined


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("series", type=str.lower, choices=SERIES)
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument("--match", help="discipline or event details, with optional Distance in discipline names")
    filters.add_argument("--substring", help="match any text fragment, including inside discipline names")
    parser.add_argument("--json", action="store_true")
    url = NATIONAL
    try:
        args = parser.parse_args(argv)
        url = NATIONAL if args.series == "national" else STATES
        query = args.substring if args.substring is not None else args.match
        term = plain(query)
        if query is not None and not term:
            raise Invalid("Enter nonblank search text")
        page = fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=1000000)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        rows, info = parse(page, args.series, today)
        if args.substring is not None:
            selected = [r for r in rows if term in plain(r["discipline"] + " " + r["details"])]
        else:
            selected = [r for r in rows if matches(r, term)]
        meta = provenance(url, "AusTriathlon", licence="© AusTriathlon Ltd. All rights reserved.")
        meta.update(**info, returned=len(selected))
        if not selected:
            if info["partial"]:
                return error_envelope(6, "No verified match in partial series", meta)
            return error_envelope(2, "No match in this series", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, "AusTriathlon"))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Calendar unavailable. {exc}", provenance(url, "AusTriathlon"),
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify championship listings. {exc}", provenance(url, "AusTriathlon"))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print("AusTriathlon", m["source_url"], "modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["series"], m["season"], m["returned"], "of", m["total"], "cards.", m["note"])
        if m["series_qualification"]:
            print(m["series_qualification"])
        if m["count_conflict"]:
            print("Partial. Series description claims", m["stated_count"], "events.")
        if m["dates_out_of_order"]:
            print("Partial. Dates appear out of order. Season membership uncertain.")
        if m["skipped"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print(row["date_label"], row["discipline"], row["details"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
