#!/usr/bin/env python3
"""Read one Hobbiton tour's departure, duration and price panels."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

ROOT = "https://www.hobbitontours.com/experiences/"
TERMS = "https://www.hobbitontours.com/terms-and-conditions/"
OWNER = "Hobbiton Movie Set Tours"
TOURS = {
    "signature": "hobbiton-movie-set-tour",
    "matamata": "matamata",
    "lunch": "tourmealcombo",
    "evening": "evening-banquet-tour",
    "breakfast": "second-breakfast",
    "behind": "behind-the-scenes-tour",
}
PREFIX = '<div class="c-hero__booking-segment-'
ITEM = PREFIX + 'item">'
MONTHS = "January February March April May June July August September October November December".split()


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def fare(item):
    bold, = re.findall(PREFIX + r'bold">\s*([^<]+)', item)
    amount = clean(bold)
    note, = re.findall(PREFIX + r'note">(.*?)</div>', item, re.S)
    label = clean(note)
    tips = re.findall(r'<div class="c-tooltip__content">(.*?)</div>', item, re.S)
    tip = clean(tips[0]) if tips else None
    if len(tips) > 1 or (not label.upper().startswith("ADULT ") and not tip):
        raise ValueError("Missing or repeated fare conditions")
    expiry = None
    if amount == "FREE":
        if "ticket" not in (label + " " + tip).lower():
            raise ValueError("Missing free ticket terms")
    elif re.fullmatch(r"\$[1-9]\d*\.\d{2}", amount):
        (day, month, year), = re.findall(r"until (\d{1,2}) ([A-Za-z]+) (\d{4})", label)
        expiry = datetime(int(year), MONTHS.index(month) + 1, int(day)).date()
    else:
        raise ValueError("Unknown price format")
    if not re.search(r"\(.+?\)", label) or item.count("$") != int(expiry is not None):
        raise ValueError("Changed age, family or price details")
    return dict(price=amount, label=label, conditions=tip, valid_until=expiry.isoformat() if expiry else None)


def parse(page, tour, today):
    if "</html>" not in page or "\ufffd" in page or "pagination" in page:
        raise ValueError("Incomplete or paged listing")
    empty_page.no_next_page(page)
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    if canonical != ROOT + TOURS[tour] + "/":
        raise ValueError("Redirected or mismatched tour")
    page = re.sub(r"<(script|style|svg)\b.*?</\1>", "", page, flags=re.I | re.S)
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    parts = re.split(r'<div class="c-hero__booking-segment c-hero__booking-([^"]+)">', page)
    if parts[1::2] != ["departure", "duration", "price"] or not clean(title):
        raise ValueError("Changed tour panels")
    departure, duration, prices = parts[2::2]
    prices, _ = prices.split('<header class="c-page-header">', 1)
    departure, duration = clean(departure), clean(duration)
    if (not departure.startswith("Departure ") or "Matamata" not in departure
            or not re.match(r"Duration \d.*HOURS", duration) or "transport" not in duration):
        raise ValueError("Missing departure location or duration")
    if tour in ("evening", "breakfast"):
        checkin, = re.findall(r"Please check in no later than \d+ minutes before your tour departure time\.", clean(page))
        departure += " " + checkin
    heading, *items = prices.split(ITEM)
    rows = [fare(item) for item in items]
    kinds = [row["label"].split()[0].upper() for row in rows]
    expected = ["ADULT", "YOUTH", "CHILD", "INFANT"]
    if tour in ("signature", "matamata"):
        expected = ["ADULT", "YOUTH", "FAMILY", "CHILD/INFANT"]
    elif tour == "lunch":
        expected = ["ADULT", "YOUTH", "CHILD/INFANT"]
    if (clean(heading) != "Price" or kinds != expected or prices.count(PREFIX + 'bold">') != len(rows)
            or [row["price"] == "FREE" for row in rows] != [False] * (len(rows)-1) + [True]):
        raise ValueError("Unexpected ticket categories or missing prices")
    notice = ("Published panels only. Availability and update time unknown. "
              "Keep fare conditions and departure exceptions. Local time Pacific/Auckland.")
    expired = [r["label"].split()[0] for r in rows if r["valid_until"] and r["valid_until"] < today.isoformat()]
    if expired:
        notice += " Expired fares for " + ", ".join(expired) + ". Current prices unknown."
    if tour == "matamata":
        notice += (" Duration uncertain. At verification the signature page's family offer said 3.5 hours "
                   "while this tour's duration panel said 4 hours.")
    if "Sunday 12 January 2027" in departure:
        notice += " Closure weekday and date conflict in the source. Exact reopening unverified."
    return rows, dict(tour=clean(title), departure=departure, duration=duration, notice=notice)


def terms(page, tour):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete ticket terms")
    paragraphs = [clean(p) for p in re.findall(r"<li><p>(.*?)</p></li>", page, re.S)]
    starts = ["All visitors must have a ticket", "All visitors under the age", "Fare types selected"]
    if tour in ("signature", "matamata"):
        starts.append("Family Pass tickets")
    notes = []
    for intro in starts:
        matches = [p for p in paragraphs if p.startswith(intro)]
        if len(matches) != 1:
            raise ValueError("Missing or repeated ticket terms")
        notes.append(matches[0])
    return notes


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={"www.hobbitontours.com"}, timeout=15, max_bytes=1_000_000, same_page=True)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("tour", choices=TOURS)
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        url += TOURS[args.tour] + "/"
        page = fetch(url)
        rows, fields = parse(page, args.tour, nztime.now().date())
        fields["ticket_terms"] = terms(fetch(TERMS), args.tour)
        fields["terms_url"] = TERMS
        if "under the age of 14" in fields["ticket_terms"][1] and "14 years or" in rows[1]["conditions"]:
            fields["notice"] += " Sources differ on age 14. Accompaniment requirement unclear at that age."
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, TypeError) as exc:
        code, message, retry = 6, f"Cannot verify tour: {exc}", None
    else:
        meta = provenance(url, OWNER, licence="Copyright Hobbiton Movie Set Tours. All rights reserved.")
        meta.update(**fields, currency="NZD", total=len(rows), returned=len(rows), paging_complete=True,
                    updated_at=None)
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(fields["tour"], fields["notice"], fields["departure"], fields["duration"], sep="\n")
            print(f"NZD | {len(rows)} ticket categories")
            for row in rows:
                print(row["price"], row["label"], row["conditions"] or "")
            print(TERMS, *fields["ticket_terms"], sep="\n")
            print(url, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(f"{url} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
