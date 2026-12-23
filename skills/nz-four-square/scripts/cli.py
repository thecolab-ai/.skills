#!/usr/bin/env python3
"""Read the public Four Square NZ directory and branch hours."""
import argparse
import html
import json
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

BASE = "https://www.foursquare.co.nz"
FINDER = BASE + "/store-finder"
OWNER = "Foodstuffs (N.Z.) Limited"
TERMS = BASE + "/about/terms-and-conditions"
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
HOLIDAYS = {
    "Christmas Eve": (12, 24),
    "Christmas": (12, 25),
    "Christmas Day": (12, 25),
    "Boxing Day": (12, 26),
    "New Year's Eve": (12, 31),
    "New Year's Day": (1, 1),
    "Day after New Year's Day": (1, 2),
}
PATH = r"/(?:upper-north|lower-north|south)-island/[a-z0-9-]+/([a-z0-9-]+)"
TIME = r"(?:[1-9]|1[0-2]):[0-5][0-9](?:am|pm)"
HOURS_ROW = re.compile(
    r"<tr\b[^>]*>\s*<th\b[^>]*>((?:[^<]|<span\b[^>]*>[^<]*</span>)*)</th>"
    r"\s*<td\b[^>]*>([^<]*)</td>\s*</tr>"
)


class InputError(ValueError):
    pass


class HolidayHoursError(ValueError):
    """A published hours label cannot be reconciled with the NZ calendar."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def fold(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold())
                   if not unicodedata.combining(c))


def page(url):
    data = nzfetch.fetch_text(url, allowed_hosts={"www.foursquare.co.nz"},
                              timeout=12, max_bytes=5_000_000)
    if "</html>" not in data or "\ufffd" in data:
        raise ValueError("Incomplete or corrupt Four Square page")
    return re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", data, flags=re.S | re.I)


def stores(data):
    # The finder also links each store in a separate regional index.
    links = Counter(re.findall(r'href="(/[^"]+-island/[^"]*)"', data))
    cards = re.findall(
        r'<p\b[^>]*>([^<>]*)</p>\s*<p\b[^>]*>([^<>]*)</p>\s*'
        r'<a\b[^>]*href="([^"]*)"[^>]*>Store details</a>', data)
    if (not cards or len(cards) != data.count(">Store details</a>")
            or len(cards) != len(links) or any(n != 2 for n in links.values())
            or re.search(r'rel="next"|>Load more<|>Next page<', data, re.I)):
        raise ValueError("Incomplete Four Square directory or changed pagination")
    index = {}
    for name, address, path in cards:
        match = re.fullmatch(PATH, path)
        if not match or path not in links or match[1] in index:
            raise ValueError("Unexpected or duplicate store link")
        if not clean(name).startswith("Four Square ") or not clean(address):
            raise ValueError("Missing branch name or address")
        index[match[1]] = dict(id=match[1], name=clean(name), address=clean(address),
                               region=path.split("/")[2].replace("-", " "), url=BASE + path)
    return index


def detail(data, store):
    def one(pattern, optional=False):
        values = re.findall(pattern, data, re.S)
        if optional and not values:
            return None
        if len(values) != 1 or not clean(values[0]):
            raise ValueError("Missing or ambiguous branch details")
        return clean(values[0])

    if (one(r"<h1\b[^>]*>(.*?)</h1>") != store["name"]
            or one(r"<address\b[^>]*>(.*?)</address>") != store["address"]):
        raise ValueError("Branch page does not match store finder")
    phone = one(r'<a\b[^>]*href="tel:[^"]+"[^>]*>(.*?)</a>', optional=True)
    if phone is not None and not re.fullmatch(r"[+()0-9 -]{7,24}", phone):
        raise ValueError("Unrecognised phone format")
    tables = re.findall(r'<table\b[^>]*aria-labelledby="fsq-open-hours-title"[^>]*>(.*?)</table>', data, re.S)
    if len(tables) != 1:
        raise ValueError("Expected one seven-day opening hours table")
    body = re.fullmatch(r"\s*<tbody\b[^>]*>(.*?)</tbody>\s*", tables[0], re.S)
    if not body:
        raise ValueError("Missing opening hours table body")
    rows = HOURS_ROW.findall(body[1])
    if len(rows) != 7 or HOURS_ROW.sub("", body[1]).strip():
        raise ValueError("Incomplete or malformed opening hours rows")

    labels = []
    hours = []
    for label, value in rows:
        label = clean(label)
        value = clean(value)
        if not label or not re.fullmatch(f"{TIME} - {TIME}|Closed", value):
            raise ValueError("Unrecognised opening hours")
        labels.append(label)
        hours.append(dict(label=label.removesuffix(" Today").removesuffix(" Tomorrow"), hours=value))

    today = datetime.now(NZ).date()
    for offset, label in enumerate(labels):
        date = today + timedelta(days=offset)
        expected = {DAYS[date.weekday()]}
        expected.update(name for name, month_day in HOLIDAYS.items()
                        if month_day == (date.month, date.day))
        if offset < 2:
            relative = ("Today", "Tomorrow")[offset]
            expected |= {f"{name} {relative}" for name in expected} | {relative}
        if label.replace("’", "'") not in expected:
            raise HolidayHoursError(
                f"Four Square's holiday hours table is inconsistent for {date.isoformat()}. Check with the store."
            )
    if labels[0].split()[-1] != "Today":
        raise ValueError("Missing Today marker")
    warning = "Undated schedule. Holiday exceptions may be missing. Live opening status unknown."
    return dict(store, phone=phone, hours=hours, time_zone="Pacific/Auckland", warning=warning)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    for command, help_text in (("search", "name, region or address substring"),
                               ("hours", "exact store ID from search")):
        p = sub.add_parser(command, help=help_text, allow_abbrev=False)
        p.add_argument("query", help=help_text)
        p.add_argument("--json", action="store_true")
    url = FINDER

    def meta():
        return provenance(url, OWNER, licence="All rights reserved. " + TERMS)

    try:
        args = parser.parse_args(argv)
        query = fold(args.query.strip())
        if not query or not any(c.isalnum() for c in query):
            raise InputError("Provide a store name, place, postcode or ID")
        directory = stores(page(FINDER))
        if args.command == "hours":
            if query not in directory:
                raise InputError("Unknown branch ID. Use search first.")
            store = directory[query]
            url = store["url"]
            rows = [detail(page(url), store)]
        else:
            rows = [s for s in directory.values() if any(
                query in fold(s[k]) for k in ("name", "region", "address", "id"))]
            if not rows:
                raise InputError("No matching store in the published finder")
        result = result_envelope(rows, dict(meta(), total=len(rows), paging_complete=True,
                                            directory_count=len(directory), update_date=None))
    except InputError as exc:
        result = error_envelope(2, str(exc), meta())
    except nzfetch.Blocked as exc:
        result = error_envelope(4, f"Blocked: {exc}", meta(), retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        result = error_envelope(5, f"Network error: {exc}", meta())
    except ValueError as exc:
        result = error_envelope(6, str(exc), meta())

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{len(rows)} matches from {len(directory)} listed stores (complete page)")
        for row in rows:
            print(f"{row['name']} [{row['id']}] — {row['address']} — {row['url']}")
            if "hours" in row:
                print(row["phone"] or "Phone not listed", row["time_zone"])
                for item in row["hours"]:
                    print(item["label"], item["hours"])
                print(row["warning"])
        print(url, "retrieved", result["meta"]["retrieved_at"], "• update date unknown")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
