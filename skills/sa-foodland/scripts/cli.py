#!/usr/bin/env python3
"""Find Foodland supermarkets and regular trading hours."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.foodlandsa.com.au"
URL = "https://www.foodlandsa.com.au/stores/"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "Public Holiday")
TIME = r"(?:[1-9]|1[0-2]):[0-5]\d[ap]m"
SCOPE = "Regular hours in local time. No confirmation for specific dates or holidays."


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(text):
    return " ".join(html.unescape(text).split())


def field(card, pattern, label):
    values = re.findall(pattern, card, re.S)
    if len(values) != 1 or not clean(values[0]):
        raise ValueError(f"Missing or ambiguous {label}")
    return clean(values[0])


def store(card):
    name = field(card, r'class="card__title--text">([^<]+)</span>', "store name")
    address = field(card, r'class="card__address">([^<]+)</p>', "address")
    state = re.search(r'\b(SA|NSW),? (\d{4})$', address)
    if not state or (state[1] == "NSW" and "Broken Hill" not in address):
        raise ValueError("Unrecognised location or postcode")
    zone = "Australia/Adelaide" if state[1] == "SA" else "Australia/Broken_Hill"
    phone = None if 'href="tel:"></a>' in card else field(card, r'href="tel:[^"]+">([^<]+)</a>', "store phone")
    schedule = field(card, r'<ul class="store__operating-hours [^"]*">(.*?)</ul>', "hours")
    pairs = re.findall(r'<li>\s*<span class="column-left">([^<]+)</span>\s*'
                       r'<span class="column-right">([^<]+)</span>\s*</li>', schedule)
    if len(pairs) != schedule.count("</li>"):
        raise ValueError("Unrecognised opening hours row")
    hours = dict.fromkeys(DAYS)
    for day, period in pairs:
        if day not in hours or hours[day] is not None or not re.fullmatch(f"{TIME} - {TIME}", period):
            raise ValueError("Unexpected day or time in opening hours")
        hours[day] = period
    if not all(hours[day] for day in DAYS[:6]):
        raise ValueError("Incomplete regular hours")
    return {"name": name, "address": address, "postcode": state[2], "phone": phone,
            "time_zone": zone, "hours": hours}


def directory(doc):
    if not doc.rstrip().endswith("</html>"):
        raise ValueError("Truncated directory")
    choices = re.findall(r'name="store_id"[^>]*value="(\d+)"', doc)
    cards = re.findall(r'<li class="stores__list"[^>]*data-id="(\d+)"[^>]*>(.*?)</article>', doc, re.S)
    if (not choices or len(set(choices)) != len(choices)
            or sorted(choices) != sorted(key for key, _ in cards)
            or len(cards) != doc.count('class="card__store"')):
        raise ValueError("Store selector and store cards do not match")
    return [store(card) for _, card in cards]


def meta():
    return provenance(URL, "Foodland SA", licence="© Foodland SA")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    find = parser.add_subparsers(required=True).add_parser("find", help="Find all matching stores", allow_abbrev=False)
    find.add_argument("query", help="Store name, address fragment or postcode")
    find.add_argument("--json", action="store_true")
    try:
        query = " ".join(parser.parse_args(argv).query.casefold().split())
        if not query or (query.isdigit() and len(query) != 4):
            raise InvalidInput("Enter a store, suburb or four-digit postcode")
        doc = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=10, max_bytes=2_000_000)
        stores = directory(doc)
        if query.isdigit():
            rows = [s for s in stores if s["postcode"] == query]
        else:
            rows = [s for s in stores if query in s["name"].casefold() or query in s["address"].casefold()]
        if not rows:
            raise InvalidInput("No matching store in the Foodland SA directory")
        return result_envelope(rows, {**meta(), "directory_total": len(stores), "total": len(rows),
                                     "paging_complete": True, "data_date": None, "scope": SCOPE})
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.Blocked as exc:
        return error_envelope(4, f"network error: blocked: {exc}", meta(), retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        return error_envelope(5, f"network error: {exc}", meta())
    except ValueError as exc:
        return error_envelope(6, f"Directory format error: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{URL} • retrieved {info['retrieved_at']} • data date unknown")
        print(f"{info['total']} matches in {info['directory_total']} stores. {SCOPE}")
        for row in data["results"]:
            print(f"{row['name']} • {row['address']} • {row['phone'] or 'phone unknown'} • {row['time_zone']}")
            for day, hours in row["hours"].items():
                print(f"  {day:15} {hours or 'unknown'}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
