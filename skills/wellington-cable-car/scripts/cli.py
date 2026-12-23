#!/usr/bin/env python3
"""Read ordinary hours and visitor fares from Wellington Cable Car."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.wellingtoncablecar.co.nz/timetable-fares"
OWNER = "Wellington Cable Car Limited"
GROUPS = {"one-way": "One-Way", "return": "Return", "family": "Family (Return)", "supergold": "New Zealand SuperGold"}
DAYS = ("Monday - Thursday", "Friday", "Saturday", "Sunday & Public Holidays")
RIDERS = ("Adult", "Child", "Concession", "Infant")
HOURS = r"(?:1[0-2]|[1-9]):[0-5]\d[ap]m"
WARNING = ("Ordinary timetable only. Exceptions and closures may apply. Holiday hours are not read "
           "from linked files. The operator gives no table update date. Freshness unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    fragment = re.sub(r"</?(?:span|a|strong|em)\b[^>]*>", "", fragment)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def tables(page):
    found = {}
    sections = re.split(r"<h5\b[^>]*>(.*?)</h5>", page, flags=re.S)
    for title, body in zip(sections[1::2], sections[2::2]):
        key = clean(title)
        if key not in ("Opening hours", *GROUPS.values()):
            continue
        table = re.findall(r"<table><tbody>(.*?)</tbody></table>", body, re.S)
        if key in found or len(table) != 1:
            raise ValueError(f"Missing or repeated table for {key}")
        rows = re.findall(r"<tr><td>(.*?)</td><td>(.*?)</td></tr>", table[0], re.S)
        if table[0].count("<td") != len(rows)*2 or table[0].count("<tr") != len(rows):
            raise ValueError(f"Unexpected columns for {key}")
        found[key] = [(clean(a), clean(b)) for a, b in rows]
    if set(found) != {"Opening hours", *GROUPS.values()} or page.count("<table") != len(found):
        raise ValueError("Changed timetable or fare sections")
    return found


def notice(page):
    header = re.findall(r'<nav\b[^>]*id="navbar-top"[^>]*>(.*?)</nav>', page, re.S)
    if len(header) != 1:
        raise ValueError("Cannot verify notice area")
    message = clean(header[0])
    links = set()
    for href, label in re.findall(r'<a\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>', page, re.S):
        if not re.search("holiday|timetable", clean(label), re.I):
            continue
        url = urljoin(URL, html.unescape(href))
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc != "www.wellingtoncablecar.co.nz":
            raise ValueError("Unexpected timetable link")
        if parts.path != "/timetable-fares":
            links.add(url)
    return message or None, sorted(links)


def eligibility(page):
    result = {}
    for header, body in re.findall(
        r'<h5\b[^>]*>((?:(?!</h5>).)*)</h5>\s*<div[^>]*class="accordion-collapse[^"]*"[^>]*>\s*'
        r'<div class="accordion-body">\s*<div[^>]*>(.*?)</div>', page, re.S
    ):
        title = clean(header)
        if title in ("Children", "Concession", "NZ SuperGold"):
            if title in result or not clean(body):
                raise ValueError("Empty or repeated fare conditions")
            result[title] = clean(body)
    if len(result) != 3:
        raise ValueError("Missing child, concession or SuperGold conditions")
    return result


def parse(page, command, group=None):
    if "</html>" not in page or "\ufffd" in page or re.search(r'rel=["\']next', page):
        raise ValueError("Incomplete or paginated timetable and fares page")
    data = tables(page)
    schedule = re.findall(r"<h5><strong>Schedule</strong></h5>\s*<p>(.*?)</p>", page, re.S)
    if len(schedule) != 1 or not clean(schedule[0]):
        raise ValueError("Missing schedule and validity information")
    banner, links = notice(page)
    meta = provenance(URL, OWNER, licence="All rights reserved")
    meta.update(source_date=None, time_zone="Pacific/Auckland", warning=WARNING,
                notice=banner, timetable_links=links, schedule=clean(schedule[0]), paging_complete=True)
    rows = []
    if command == "hours":
        for label, hours in data["Opening hours"]:
            if not re.fullmatch(HOURS + " - " + HOURS, hours):
                raise ValueError("Unrecognised ordinary opening hours")
            rows.append({"days": label, "ordinary_hours": hours})
        if tuple(r["days"] for r in rows) != DAYS:
            raise ValueError("Missing or unexpected opening days")
    else:
        meta.update(currency="NZD", conditions=eligibility(page))
        for code, name in GROUPS.items():
            prices = data[name]
            labels = {"one-way": RIDERS, "return": RIDERS, "family": ("1 adult", "2 adults"),
                      "supergold": ("Off-peak", "On-peak")}[code]
            if len(prices) != len(labels):
                raise ValueError(f"Incomplete {name} fares")
            for (rider, amount), label in zip(prices, labels):
                if not re.match(re.escape(label) + r"\b", rider) or not re.fullmatch(r"Free|(?:From )?\$\d+(?:\.\d{2})?", amount):
                    raise ValueError(f"Unexpected {name} rider or fare")
                rows.append({"group": code, "ticket": name, "passenger": rider, "fare": amount})
    meta["total"] = len(rows)
    if group:
        rows = [r for r in rows if r["group"] == group]
    meta["returned"] = len(rows)
    return result_envelope(rows, meta)


def display(data):
    meta = data["meta"]
    print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
    print(f"{meta['returned']}/{meta['total']} rows | complete page | Pacific/Auckland | {WARNING}")
    if meta["notice"]:
        print(meta["notice"])
    for link in meta["timetable_links"]:
        print(link)
    print(meta["schedule"])
    for row in data["results"]:
        if "fare" in row:
            print(f"{row['ticket']} | {row['passenger']} | {row['fare']} (NZD)")
        else:
            print(f"{row['days']} | {row['ordinary_hours']}")
    for title, conditions in meta.get("conditions", {}).items():
        print(f"{title} | {conditions}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    fares = commands.add_parser("fares", help="visitor fares in NZD")
    fares.add_argument("--group", choices=list(GROUPS))
    for child in (fares, commands.add_parser("hours", help="ordinary hours and notices")):
        child.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.wellingtoncablecar.co.nz"}, timeout=10, max_bytes=500_000)
        data = parse(page, args.command, getattr(args, "group", None))
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        display(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
