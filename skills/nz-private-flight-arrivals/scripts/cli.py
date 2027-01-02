#!/usr/bin/env python3
"""List the airports where New Zealand Customs says international private and non-scheduled flights can arrive."""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from customs_page import page
from runner import NZ, InputError, Parser, SourceError, execute, fetch, plain, text_of

HOST = "www.customs.govt.nz"
PAGE = "https://www.customs.govt.nz/travel-to-and-from-new-zealand/travel-by-air/private-and-non-scheduled-flights"
PUBLISHER = "New Zealand Customs Service"
LICENCE = "CC BY 4.0, New Zealand Customs Service. https://www.customs.govt.nz/about-us/about-this-website/copyright"
STATUS = ["Customs Place", "Place of First Arrival (MPI)"]
CODES = {"akl": "auckland", "nzaa": "auckland", "wlg": "wellington", "nzwn": "wellington", "chc": "christchurch",
         "nzch": "christchurch", "zqn": "queenstown", "nzqn": "queenstown", "dud": "dunedin", "nzdn": "dunedin",
         "hlz": "hamilton", "nzhn": "hamilton"}
GENERIC = {"airport", "international", "aerodrome", "airfield", "nz", "the", "new", "zealand"}
OLD = timedelta(days=730)


def read(where):
    where["url"] = PAGE
    body = page(text_of(fetch(PAGE, HOST)), PAGE)
    if not body["updated"]:
        raise SourceError("the page no longer shows when it was updated")
    found = [(s, i) for s in body["sections"] for i, line in enumerate(s["lines"])
             if "both customs places and places of first arrival" in plain(line) and line.endswith(":")]
    if len(found) != 1:
        raise SourceError("the airport list is missing or its introduction has changed")
    section, start = found[0]
    names, rest = [], []
    for line in section["lines"][start + 1:]:
        (names if line.startswith("- ") and not rest else rest).append(line)
    names = [n[2:] for n in names]
    other = [line for line in rest if "not on this list" in line]
    if not names or not other:
        raise SourceError("the airport list or the paragraph about other airports is missing")
    good = [n for n in names if re.search(r"\b(airport|aerodrome|airfield)\b", n, re.I)]
    skipped = [n for n in names if n not in good]
    if not good:
        raise SourceError("nothing in the list reads as an airport")
    old = datetime.now(NZ) - datetime.fromisoformat(body["updated"]) > OLD
    facts = {"licence": LICENCE, "latest_data": body["updated"], "listed": len(good), "list_introduction": section["lines"][start],
             "other_airports": other[0], "links": section["links"], "partial": bool(skipped), "skipped_count": len(skipped), "skipped": skipped,
             "warning": f"the page was last updated on {body['updated'][:10]}, more than two years ago" if old else None}
    return [{"airport": n, "status": STATUS} for n in good], facts


def airports(args, where):
    records, facts = read(where)
    return records, {**facts, "note": "Listed airports have both statuses. The page does not give an airport's status one by one."}


def find(args, where):
    words = [CODES.get(w, w) for w in re.findall(r"[a-z0-9]+", plain(args.name))]
    words = [w for w in words if w not in GENERIC]
    if not words or max(map(len, words)) < 3:
        raise InputError("give the airport's name, such as Dunedin")
    records, facts = read(where)
    found = [r for r in records if all(re.search(rf"\b{re.escape(w)}", plain(r["airport"])) for w in words)]
    note = ("On the published list." if found else
            f"No airport on the published list matches {args.name!r}. Check the spelling against the airports command. "
            "An airport that is not on the list is not thereby closed to these flights: see other_airports.")
    return found, {**facts, "note": note}


def build():
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("airports", help="the published list")
    one = commands.add_parser("find", help="whether an airport is on the list")
    one.add_argument("name", help="airport name or code, such as Dunedin or DUD")
    for command in commands.choices.values():
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def show(args, records, meta):
    for r in records:
        print(f"{r['airport']} | {', '.join(r['status'])}")
    print(meta["note"])
    print(f"Customs on other airports: {meta['other_airports']}")
    for link in meta["links"]:
        print(f"{link['text']}: {link['url']}")
    if meta["warning"]:
        print(f"Warning: {meta['warning']}.")


def main(argv=None):
    return execute(argv, build, {"airports": airports, "find": find}, show, PUBLISHER, PAGE)


if __name__ == "__main__":
    raise SystemExit(main())
