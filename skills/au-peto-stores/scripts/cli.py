#!/usr/bin/env python3
"""Read PetO Australia store and service hours as printed."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://peto.com.au/find-a-peto-store"
STATES = {
    "New South Wales": ("NSW", "Australia/Sydney"),
    "ACT": ("ACT", "Australia/Sydney"),
    "Victoria": ("VIC", "Australia/Melbourne"),
    "Queensland": ("QLD", "Australia/Brisbane"),
    "Western Australia": ("WA", "Australia/Perth"),
    "Tasmania": ("TAS", "Australia/Hobart"),
}
LIST = "<h2 class='state-heading'>Store List</h2>"
CARD = "<div class='fas-store-container'>"
HOLIDAYS = "<div><h4 class='store-info--holidayhours'>Holiday Hours</h4>"
NOTE = ("Directory only. Hours are local. Holiday dates may omit the year. "
        "No update timestamp. Current opening and service availability unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


def single(pattern, text):
    found, = re.findall(pattern, text, re.S)
    if not clean(found):
        raise ValueError("empty store field")
    return clean(found)


def schedules(section):
    parts = re.split(r"<h4>([^<]+)</h4>", section)
    hours = {}
    for name, body in zip(["Store", *parts[1::2]], parts[::2]):
        lines = [clean(line) for line in re.split(r"<br\s*/?>", body) if clean(line)]
        if not lines or hours.get(name, lines) != lines or re.search(r"<(?!br\s*/?>)", body):
            raise ValueError("changed or incomplete opening hours")
        hours[name] = lines
    return hours


def store(card, state):
    code, zone = STATES[state]
    name = single(r"<h4 class='fas-header'>(.*?)</h4>", card)
    address = single(r"class='store-info--address'></div>(.*?)</div>", card)
    postcode = re.findall(r"\b[0-9]{4}\b", address)[-1]
    url = single(r"class='store-link' href='([^']+)'", card)
    if not re.fullmatch(re.escape(URL) + "/[a-z0-9-]+", url):
        raise ValueError("unexpected store page")
    services = None
    if "store-info--services" in card:
        services = single(r"class='store-info--services'></div>(.*?)</div>", card).split(" | ")
    block, = re.findall(r"class='store-info--hours'>(.*?)</div>\s*</div></div>", card, re.S)
    normal, marker, holiday = block.partition(HOLIDAYS)
    weekly = schedules(normal)
    days = "Mon Tue Wed Thu Fri Sat Sun".split()
    covered = []
    for line in weekly["Store"]:
        span, _, value = line.partition(":")
        if not value.strip():
            raise ValueError(f"missing hours for {name}")
        start, *end = span.split(" - ")
        last = end[0] if end else start
        if len(end) > 1 or days.index(start) > days.index(last):
            raise ValueError("invalid weekday range")
        covered.extend(days[days.index(start):days.index(last) + 1])
    if covered != days:
        raise ValueError(f"incomplete weekly schedule for {name}")
    return dict(name=name, state=code, address=address, postcode=postcode, timezone=zone,
                listed_services=services, weekly=weekly,
                holiday=schedules(holiday) if marker else None, url=url)


def directory(section):
    parts = re.split(r"<h2 class='state-heading'[^>]*>([^<]+)</h2>", section)
    if sorted(parts[1::2]) != sorted(STATES):
        raise ValueError("state headings changed")
    rows = []
    for state, group in zip(parts[1::2], parts[2::2]):
        cards = group.split(CARD)[1:]
        if not cards or len(cards) != group.count("View Store Page</a>"):
            raise ValueError("store count mismatch")
        rows.extend(store(card, state) for card in cards)
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("duplicate store")
    return rows


def parse(page):
    if "</html>" not in page or "\ufffd" in page or 'rel="next"' in page:
        raise ValueError("truncated or paged list")
    _, first, second = page.split(LIST)
    rows = directory(first)
    if rows != directory(second):
        raise ValueError("two store lists disagree")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--place", help="store name or address substring, or four-digit postcode")
    parser.add_argument("--state", type=str.upper, choices=sorted(v[0] for v in STATES.values()))
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = args.place.strip().casefold() if args.place is not None else ""
        if args.place is not None and (not term or term.isdecimal() and not re.fullmatch("[0-9]{4}", term)):
            raise Invalid("Enter a store name, address or four-digit postcode")
        page = nzfetch.fetch_text(URL, timeout=10, allowed_hosts={"peto.com.au"}, max_bytes=2_000_000)
        stores = parse(page)
        selected = []
        for row in stores:
            if args.state and row["state"] != args.state:
                continue
            if term.isdecimal():
                match = term == row["postcode"]
            else:
                match = term in row["name"].casefold() or term in row["address"].casefold()
            if match:
                selected.append(row)
        if not selected:
            raise Invalid("No matching PetO listing. Opening hours unknown.")
        return result_envelope(selected, dict(provenance(URL, "PetO"), directory_total=len(stores),
                               returned=len(selected), paging_complete=True, partial=True, warning=NOTE))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, "PetO"))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, "PetO"), retry_after=exc.retry_after)
    except (ValueError, IndexError) as exc:
        return error_envelope(6, f"Cannot verify PetO directory: {exc}", provenance(URL, "PetO"))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{meta['returned']} of {meta['directory_total']} listings | {URL} retrieved {meta['retrieved_at']}")
        print(NOTE)
        for row in data["results"]:
            print(f"\n{row['name']} ({row['state']}) | {row['address']} | {row['timezone']}\n{row['url']}")
            print("Services:", ", ".join(row["listed_services"] or ["unknown"]))
            for period in ("weekly", "holiday"):
                for label, hours in (row[period] or {"Store": ["unknown"]}).items():
                    print(f"{period} {label} | " + " / ".join(hours))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
