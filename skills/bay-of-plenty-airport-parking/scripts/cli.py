#!/usr/bin/env python3
"""Canonical Python CLI for bay-of-plenty-airport-parking."""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from urllib.parse import urlsplit
from html import unescape
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

TRG = "https://airport.tauranga.govt.nz/parking/parking-rates"
ROT = "https://www.rotorua-airport.co.nz/car-parking/"
SITES = {
    "tauranga": (TRG, "Tauranga City Council",
                 "© Tauranga City Council. Personal, informational and non-commercial use only. "
                 "Attribute and preserve copyright. https://www.tauranga.govt.nz/terms-of-use"),
    "rotorua": (ROT, "Rotorua Airport", "© Rotorua Airport. No open licence stated."),
}


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


def text(html):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def elements(tag, html):
    parts = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", html, re.S)
    if not parts or len(parts) != len(re.findall(rf"<{tag}\b", html)):
        raise ValueError(f"missing or incomplete fare {tag}")
    return parts


def cells(row, tag="td"):
    return [text(c) for c in elements(tag, row)]


def prices(park, rows, expected, padding=False):
    if len(rows) != len(expected):
        raise ValueError(f"{park} price row count changed")
    result = []
    for row, pattern in zip(rows, expected):
        duration, price, *rest = cells(row)
        if (rest != ([""] if padding else []) or not re.fullmatch(pattern, duration)
                or not re.fullmatch(r"Free|\$\d+(?:\.\d{2})?", price)):
            raise ValueError(f"{park} unexpected band, fee or column")
        result.append(dict(car_park=park, band=duration, fee=price))
    return result


def tauranga(page):
    before = text(page.partition("<table")[0])
    match = re.search(r"(We offer a free .*?time of entry\.) Parking fees as at (\d+ \w+ \d{4})\.$", before)
    if not match:
        raise ValueError("missing free parking rule or fee date")
    as_at = datetime.strptime(match[2], "%d %B %Y").date()
    if as_at > datetime.now(NZ).date():
        raise ValueError("future fee date")
    short, long = elements("table", page)
    both = text(page.partition("</table>")[2].partition("<table")[0])
    if not both.startswith("First ") or "free in each car park" not in both:
        raise ValueError("missing pickup and drop-off terms")
    minutes = re.findall(r"(\d+) minutes?\b", match[1] + " " + both)
    if len(minutes) != 3 or len(set(minutes)) != 1:
        raise ValueError("inconsistent free periods")
    results = []
    for park, last, table in [("Short term", 8, short), ("Long term", 10, long)]:
        title, header, *rows = elements("tr", table)
        if (cells(title, "th") != [f"Airport Carpark Charges ({park.title()})", ""]
                or cells(header, "th") != ["Time", f"{park} fee"]):
            raise ValueError("Tauranga car park headings changed")
        expected = ["Up to 1 hour", *[f"{i}-{i+1} hours" for i in range(1, 8)], "1 day",
                    *[f"{i} days or part there ?of" for i in range(2, last + 1)],
                    rf"{last}\+ days [–-] additional per day \(no maximum\)", "Lost Ticket"]
        results.extend(prices(park, rows, expected))
    return results, [match[1], both], as_at.isoformat()


def rotorua(page):
    table, = elements("table", page)
    header, *rows = elements("tr", table)
    if cells(header, "th") != ["Time", "Cost", ""]:
        raise ValueError("Rotorua car park headings changed")
    if rows and cells(rows[-1]) == ["", "", ""]:
        rows.pop()
    bands = [r"Up to 1 hour \(60 minutes FREE\)", "1-2 hours", "2-4 hours", "4-8 hours", "8-24 hours",
             *[f"Day {i}" for i in range(2, 7)], "Day 7 - Day 28"]
    result = prices("Public car park", rows, bands, padding=True)
    intro = page.partition("Rotorua Airport Parking Rates")[2].partition("<table")[0]
    rules = [text(p) for p in elements("p", intro)]
    cap = re.search(r"<p[^>]*>(Maximum of [^<]+)</p>", page.partition("</table>")[2])
    if (len(rules) != 3 or "60 minutes FREE" not in rules[0] or result[0]["fee"] != "Free"
            or not rules[1].startswith("Day 1 - 3 ") or not rules[2].startswith("Day 4 onwards ")
            or not all("per 30 minutes" in r and "per day" in r for r in rules[1:])
            or not cap or "28 days" not in cap[1] or "thereafter" not in cap[1]):
        raise ValueError("Rotorua free period or charging rules changed")
    maximum = re.search(r"Max (\$[0-9.]+) per month", rules[2])
    if (not maximum or maximum[1] != result[-1]["fee"]
            or not text(cap[1]).startswith(f"Maximum of {maximum[1]} per 28 days")):
        raise ValueError("inconsistent Rotorua 28 day cap")
    return result, [*rules, text(cap[1])], None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Bay of Plenty airport parking rates", allow_abbrev=False)
    parser.add_argument("airport", choices=SITES, type=str.lower)
    parser.add_argument("--json", action="store_true")
    url, owner, licence = TRG, "Tauranga City Council and Rotorua Airport", None
    try:
        args = parser.parse_args(argv)
        url, owner, licence = SITES[args.airport]
        page = nzfetch.fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=12)
        if "</html>" not in page or re.search(r'pagination|rel="next"', page):
            raise ValueError("incomplete or paginated parking rates")
        rows, rules, stamp = (tauranga if url == TRG else rotorua)(page)
        meta = provenance(url, owner, licence=licence, latest_data=stamp)
        meta.update(currency="NZD", time_zone="Pacific/Auckland", total=len(rows), paging_complete=True,
                    fees_as_at=stamp, conditions=rules,
                    note="Published bands only. Current validity unknown. "
                         + ("Quote both the table and half-hour rules. Exact charge within bands unknown."
                            if url == ROT else "Keep the free period with both tables."))
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if "--json" in argv:
            meta = provenance(url, owner, licence=licence)
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({url})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(licence)
        print(f"{owner} | NZD | {len(rows)} rows | fees as at {stamp or 'unknown'}")
        print(*rules, meta["note"], sep="\n")
        for r in rows:
            print(f"{r['car_park']} | {r['band']} | {r['fee']}")
        print(f"{url} retrieved {meta['retrieved_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
