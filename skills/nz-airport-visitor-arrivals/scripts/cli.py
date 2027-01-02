#!/usr/bin/env python3
"""Overseas visitor arrivals by New Zealand airport, from Stats NZ's monthly workbook."""
from __future__ import annotations

import argparse
import math
import re
from datetime import datetime

import statsnz
from skillbase import Answer, Changed, Fail, Parser, plain, run

INDEX = (statsnz.SITE + "/information-releases/?categoryFiltersID=139&dateFiltersID=379"
         "&filters=International%20travel%2CInformation%20releases")
RELEASE = statsnz.SITE + "/information-releases/international-travel-{month}-{year}/"
LICENCE = "CC BY 4.0, attribute Stats NZ (https://www.stats.govt.nz/about-us/copyright/)"
MONTHS = ("january february march april may june july august september october november december").split()
CODES = {"akl": "auckland", "chc": "christchurch", "zqn": "queenstown", "wlg": "wellington", "hlz": "hamilton",
         "dud": "dunedin", "rot": "rotorua", "pmr": "palmerston north", "ivc": "invercargill", "nsn": "nelson"}
TITLE = re.compile(r"Key characteristics of visitors(?: from (?:the )?(.+))?")
PERIOD = re.compile(r"(?:(?P<month>[A-Z][a-z]+) month|Year ended (?P<year>[A-Z][a-z]+)) \d{4}\D\d{2,4}")
COUNTED = ("Counts are overseas residents staying under 12 months, at the port where Customs processed them. "
           "They are not all passengers, domestic travellers or returning New Zealand residents.")


def month(value: str) -> tuple[int, int]:
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", value):
        raise argparse.ArgumentTypeError("use YYYY-MM, for example 2026-10")
    return int(value[:4]), int(value[5:])


def releases() -> list[dict]:
    found = []
    for item in statsnz.page(INDEX)["PaginatedBlockPages"]:
        name = re.fullmatch(r"International travel: ([A-Z][a-z]+) (\d{4})", item["Title"].strip())
        if name and name[1].lower() in MONTHS:
            found.append({"month": f"{name[2]}-{MONTHS.index(name[1].lower()) + 1:02d}", "title": item["Title"].strip(),
                          "released": item["PageDate"][:10], "url": statsnz.SITE + item["PageLink"]})
    if not found:
        raise Changed("no international travel releases on the release list")
    return sorted(found, key=lambda r: r["month"], reverse=True)


def number(text: str | None) -> float | None:
    """A published figure, or None for a symbol such as '…' (not applicable) or 'S' (suppressed)."""
    try:
        value = float(text or "")
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def tables(body: bytes) -> tuple[list[dict], list[tuple[str, str]]]:
    """The 'New Zealand port' section of every key-characteristics table."""
    found, skipped = [], []
    for sheet, cells in statsnz.workbook(body):
        title = TITLE.fullmatch(cells.get((3, "A"), ""))
        if not title:
            continue
        try:
            period = PERIOD.fullmatch(cells[4, "A"])
            if not period or (period["year"] or period["month"]).lower() not in MONTHS:
                raise ValueError("period")
            years = {}
            for column in "CDEFG":
                years[column] = int(re.match(r"20\d\d", cells[7, column])[0])
            if [years[c] - years["C"] for c in "CDEFG"] != [0, 1, 2, 3, 4] or cells[7, "H"] != "Number":
                raise ValueError("year columns")
            start = next(row for (row, column), text in cells.items() if column == "A" and text == "New Zealand port")
        except (KeyError, TypeError, ValueError, StopIteration):
            skipped.append((title[1] or "all countries", f"{sheet}: layout not recognised"))
            continue
        ports, row = {}, start + 1
        end = min((n for n, col in cells if col == "A" and n > start), default=max(n for n, _ in cells) + 1)
        while row < end:
            name = cells.get((row, "B"))
            if not name:
                if any((row, c) in cells for c in "CDEFG"):
                    skipped.append((title[1] or "all countries", f"{sheet}: missing port name in row {row}"))
                row += 1
                continue
            values = {years[c]: number(cells.get((row, c))) for c in "CDEFG"}
            change, percent = number(cells.get((row, "H"))), number(cells.get((row, "I")))
            now, before = values[years["G"]], values[years["F"]]
            row += 1
            if now is None or any(v is not None and (v < 0 or not v.is_integer()) for v in values.values()) or (change is not None and before is not None and abs(now - before - change) > 1):
                skipped.append((title[1] or "all countries", f"{sheet}: {name} (figures missing or inconsistent)"))
                continue
            ports[name] = {
                "period": f"{'Year ended ' if period['year'] else ''}{period['year'] or period['month']} {years['G']}",
                "visitors": round(now), "same_period_last_year": None if before is None else round(before),
                "change": None if change is None else round(change),
                "change_percent": None if percent is None else round(percent, 1),
                "by_year": {str(y): None if v is None else round(v) for y, v in values.items()}}
        if not ports:
            skipped.append((title[1] or "all countries", f"{sheet}: no port rows"))
            continue
        found.append({"from": title[1] or "all countries", "span": "year" if period["year"] else "month",
                      "month": (years["G"], MONTHS.index((period["year"] or period["month"]).lower()) + 1),
                      "ports": ports})
    if not any(t["from"] == "all countries" for t in found):
        raise Changed("the workbook has no 'New Zealand port' figures")
    return found, skipped


def place(value: str) -> str:
    value = plain(value).removeprefix("the ")
    return {"china": "peoples republic of china", "south korea": "republic of korea", "korea": "republic of korea",
            "usa": "united states of america", "us": "united states of america", "uk": "united kingdom"}.get(value, value)


def visitors(args) -> Answer:
    if args.month:
        year, number_ = args.month
        name = MONTHS[number_ - 1]
        url = RELEASE.format(month=name, year=year)
        wanted = f"{name.title()} {year}"
        missing = (f"Stats NZ has no international travel release for {wanted}. "
                   "A month is published about six weeks after it ends; run 'releases' to see the latest.")
    else:
        latest = releases()[0]
        url, missing = latest["url"], None
        year, number_ = month(latest["month"])
    page = statsnz.page(url, missing=missing)
    files = [d for d in statsnz.documents(page) if str(d.get("FileName") or d.get("Name")).lower().startswith(
        "international-visitor-arrivals-to-new-zealand") and str(d["DocumentLink"]).lower().endswith(".xlsx")]
    if len(files) != 1:
        raise Changed(f"expected one visitor arrivals workbook on {url}, found {len(files)}")
    link = statsnz.SITE + files[0]["DocumentLink"]
    found, skipped = tables(statsnz.get(link))
    if any(t["month"] != (year, number_) for t in found):
        raise Changed("the workbook is for a different month from its release page")

    chosen = "all countries"
    if args.origin:
        names = sorted({t["from"] for t in found} - {"all countries"})
        chosen = next((n for n in names if place(n) == place(args.origin)), None)
        if not chosen:
            if any(place(origin) == place(args.origin) for origin, _ in skipped):
                raise Changed(f"could not read the tables for {args.origin}")
            raise Fail(2, f"no airport figures for visitors from {args.origin!r}. Published places: {', '.join(names)}")
    spans = {t["span"]: t["ports"] for t in found if t["from"] == chosen}
    issues = [text for origin, text in skipped if origin == chosen]
    for span in ("year", "month"):
        if span not in spans:
            issues.append(f"No readable {span} table for {chosen}")
    listed = list(dict.fromkeys(name for ports in spans.values() for name in ports))
    wanted = []
    for asked in args.port:
        key = plain(asked).removesuffix(" airport").removesuffix(" international")
        key = CODES.get(key, key)
        match = [n for n in listed if plain(n).removesuffix(" airport") == key]
        if not match:
            if issues:
                raise Changed(f"could not confirm figures for {asked!r} in the incomplete tables")
            raise Fail(2, f"{asked!r} has no published figure for visitors from {chosen} in this release. Stats NZ lists "
                          f"a port only from about 500 arrivals, so this is not a zero. Listed: {', '.join(listed)}")
        wanted += [n for n in match if n not in wanted]
    results = [{"port": name, "visitors_from": chosen, "month": spans.get("month", {}).get(name),
                "year_ended": spans.get("year", {}).get(name)} for name in wanted or listed]
    notes = [COUNTED, "These are the figures as published in this release. Later releases can revise them."]
    for span in ("month", "year"):
        absent = [r["port"] for r in results if not r["month" if span == "month" else "year_ended"]]
        if absent:
            notes.append(f"No {span} figure available for {', '.join(absent)}. That is not a zero.")
    return Answer(results, link, latest_data=f"{year}-{number_:02d}", notes=notes,
                  skipped=issues,
                  extra={"release_page": url, "released": str(page["PageDate"])[:10], "unit": "visitor arrivals"})


def listing(args) -> Answer:
    found = releases()
    return Answer(found, INDEX, latest_data=found[0]["month"],
                  notes=["Newest releases only. Ask for an older month with 'visitors --month YYYY-MM'."])


def show(row: dict) -> str:
    if "released" in row:
        return f"{row['title']}: released {row['released']}  {row['url']}"
    lines = [f"{row['port']} (visitors from {row['visitors_from']})"]
    for span in ("month", "year_ended"):
        got = row[span]
        if got:
            change = "" if got["change"] is None else f", {got['change']:+,} on a year earlier"
            change += "" if got["change_percent"] is None else f" ({got['change_percent']:+.1f}%)"
            lines.append(f"  {got['period']}: {got['visitors']:,}{change}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    one = sub.add_parser("visitors", help="visitor arrivals by airport for a month and the year to that month")
    one.add_argument("port", nargs="*", help="airport name or code, for example Hamilton or ZQN; all when left out")
    one.add_argument("--month", type=month, metavar="YYYY-MM", help="release month; the latest when left out")
    one.add_argument("--from", dest="origin", metavar="PLACE", help="only visitors living in this country or state")
    one.set_defaults(answer=visitors)
    many = sub.add_parser("releases", help="list the newest monthly releases")
    many.set_defaults(answer=listing)
    for command in (one, many):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return run(parser, lambda args: args.answer(args), show, publisher="Stats NZ", url=INDEX, licence=LICENCE, argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
