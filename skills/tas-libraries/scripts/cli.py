#!/usr/bin/env python3
"""Read one Libraries Tasmania directory, branch or holiday page."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://libraries.tas.gov.au/"
DIRECTORY = ROOT + "locations/"
HOLIDAYS = ROOT + "holiday-hours/"
OWNER = "Libraries Tasmania"
LICENCE = "Copyright Tasmanian Government. Non-commercial use with owner and source attribution."
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
WARNING = ("Page modification dates do not confirm schedule freshness. "
           "Check holiday exceptions separately. Open-now status unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def single(pattern, page):
    match, = re.findall(pattern, page, re.S)
    return match


def directory(page):
    listing = single(r'itemprop="articleBody">\s*<ul class="locations-list">(.*?)</ul>', page)
    links = re.findall(r'<li><a href="(https://libraries\.tas\.gov\.au/locations/([a-z0-9-]+)/)">(.*?)</a></li>', listing)
    if (not links or len(links) != listing.count("<li") or len(set(k for _, k, _ in links)) != len(links)
            or re.search(r'rel="next"|class="pagination"', page)):
        raise ValueError("Incomplete, paged or changed location list")
    return [dict(branch_id=key, name=text(name), url=url) for url, key, name in links]


def schedule(table):
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if not rows or len(rows) != table.count("<tr"):
        raise ValueError("Incomplete schedule")
    result = []
    for row in rows:
        day, hours = map(text, re.findall(r"<td>(.*?)</td>", row, re.S))
        if not day or not hours:
            raise ValueError("Blank day or opening hours")
        result.append(dict(day=day, hours=hours))
    return result


def branch(page):
    name = text(single(r"<h1>(.*?)</h1>", page))
    table, note = single(r'<table class="location-page-hours">(.*?)</table>(.*?)</td>', page)
    weekly = schedule(table)
    if [r["day"] for r in weekly] != DAYS:
        raise ValueError("Expected a complete Monday to Sunday schedule")
    address = text(single(r"<h2>Address</h2>(.*?)</td>", page))
    if not address or not name:
        raise ValueError("Missing address or branch name")
    return [dict(name=name, address=address, weekly=weekly, hours_note=text(note) or None,
                 holiday_bulletin=HOLIDAYS)]


def holidays(page):
    period = single(r"holiday break from (December \d{4} to January \d{4})\.</strong>", page)
    places = single(r'Opening hours at these locations</h3>\s*<ul[^>]*>(.*?)</ul>', page)
    locations = [text(s) for s in re.findall(r"<li>(.*?)</li>", places, re.S)]
    table = single(r"<th>Date</th><th>Opening hours</th></tr></thead><tbody>(.*?)</tbody>", page)
    other = text(single(r"Opening hours at all other locations</h3>(.*?)<figure", page))
    special = schedule(table)
    if not locations or len(locations) != places.count("<li") or not all(locations) or "All other libraries" not in other:
        raise ValueError("Missing holiday locations or exceptions")
    years = dict(re.findall(r"(December|January) (\d{4})", period))
    if not special[0]["day"].endswith(" December") or not special[-1]["day"].endswith(" January"):
        raise ValueError("Holiday dates do not span the published period")
    previous = None
    for row in special:
        weekday, day, month = row["day"].split()
        date = datetime.strptime(f"{day} {month} {years[month]}", "%d %B %Y").date()
        if weekday != DAYS[date.weekday()] or (previous and (date - previous).days != 1):
            raise ValueError("Holiday dates are incomplete or inconsistent")
        previous = date
    return [dict(period=period, locations=locations, special_hours=special, all_other_locations=other)]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("branches", "hours", "holidays"):
        action = sub.add_parser(command, allow_abbrev=False)
        if command == "hours":
            action.add_argument("branch_id", help="exact identifier from branches")
        action.add_argument("--json", action="store_true")
    url = DIRECTORY
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.command == "hours":
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", args.branch_id):
                raise InputError("Use an identifier from branches")
            url = DIRECTORY + args.branch_id + "/"
        elif args.command == "holidays":
            url = HOLIDAYS
        page = nzfetch.fetch_text(url, allowed_hosts={"libraries.tas.gov.au"}, timeout=12, max_bytes=1_000_000)
        if "</html>" not in page or single(r'<link rel="canonical" href="([^"]+)"', page) != url:
            raise ValueError("Unexpected or incomplete Libraries Tasmania page")
        stamp = single(r'<meta property="article:modified_time" content="([^"]+)"', page)
        if datetime.fromisoformat(stamp).tzinfo is None:
            raise ValueError("Missing page modification offset")
        rows = {"branches": directory, "hours": branch, "holidays": holidays}[args.command](page)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(timezone="Australia/Hobart", returned=len(rows), paging_complete=True, warning=WARNING)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        if exc.status == 404 and args.command == "hours":
            code, message = 2, "Branch not found. Use an identifier from branches."
        else:
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message, retry = f"network error: {exc}", exc.retry_after
    except (ValueError, KeyError) as exc:
        code, message = 6, f"Unverified library page: {exc}"
    else:
        if "--json" in argv:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{OWNER} | Page modified {stamp} | Australia/Hobart hours\n{WARNING}")
            if args.command == "branches":
                print(f"{len(rows)} locations")
                for row in rows:
                    print(f"{row['branch_id']} | {row['name']} | {row['url']}")
            elif args.command == "hours":
                row, = rows
                print(row["name"], row["address"], sep="\n")
                for entry in row["weekly"]:
                    print(f"{entry['day']}: {entry['hours']}")
                print(row["hours_note"] or "No hours note", HOLIDAYS, sep="\n")
            else:
                row, = rows
                print(row["period"], *row["locations"], sep="\n")
                for entry in row["special_hours"]:
                    print(f"{entry['day']}: {entry['hours']}")
                print(row["all_other_locations"])
            print(url, meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
