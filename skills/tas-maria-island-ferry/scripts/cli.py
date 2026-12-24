#!/usr/bin/env python3
"""Read advertised Maria Island ferry timetables or return fares."""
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

OWNER = "Encounter Maria Island"
TIMETABLE = "https://encountermaria.com.au/timetable-pricing-luggage-check/"
FARES = "https://encountermaria.com.au/fares/"
LICENCE = "Encounter Maria Island. Protected material requires written permission."
NOTE = ("Published information only. Page modification dates do not confirm current validity. "
        "Departures depend on demand and sailing conditions. Availability unknown.")
PASSENGERS = ["Adult", "Concession", "Student", "Child", "Infant"]


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def single(pattern, section):
    matches = re.findall(pattern, section, re.S)
    if len(matches) != 1:
        raise ValueError(f"Expected one match for {pattern}")
    return matches[0]


def timetable(page):
    seasons = page.split('<div class="timetable">')[1:]
    if len(seasons) != 2 or "subject to demand and safe sailing conditions" not in text(page):
        raise ValueError("Missing timetable or operating condition")
    rows = []
    for season, section, count in zip(("SUMMER", "WINTER"), seasons, (4, 3)):
        period = text(single(r'<div class="period">(.*?)</div>', section))
        rule = single(rf"^{season} TIMETABLE \(([^()]+)\)\.$", period)
        if ":" not in rule or not rule.split(":", 1)[1].strip():
            raise ValueError("Missing seasonal exceptions")
        groups = section.split('<div class="departure">')[1:]
        if len(groups) != 2:
            raise ValueError("Missing direction")
        for destination, group in zip(("Maria Island", "Triabunna"), groups):
            label = text(single(r'<div class="departure-title">(.*?)</div>', group))
            slots = re.findall(r'<div class="departure-row">(.*?)</div>', group, re.S)
            times = [datetime.strptime(text(t), "%I:%M %p").strftime("%H:%M") for t in slots]
            if (label != "To " + destination or len(times) != count or len(times) != group.count("departure-row")
                    or sorted(set(times)) != times):
                raise ValueError("Changed or incomplete departures")
            rows.append(dict(season=season.title(), operating_days=rule, to=destination, departures=times))
    return rows


def fares(page):
    rows = []
    if (page.count("<strong>Adult:</strong>") != 2 or "National Parks Passes." not in page
            or not re.search(r"need a valid (?:a )?parks pass to visit", text(page))):
        raise ValueError("Changed fare groups or missing parks pass note")
    for title in ("Same Day Return", "Overnight Return"):
        body = single(rf"<strong>{title}</strong></p>\s*<p[^>]*>\([^<]+\)</p>\s*<p[^>]*>(.*?)</p>", page)
        prices = []
        for line in re.split(r"<br\s*/?>", body):
            category, amount, condition = single(r"^([A-Za-z]+): (Free|\$\d+\.\d\d)(?: \(([^()]+)\))?$", text(line))
            if category != "Adult" and not condition:
                raise ValueError("Missing age or eligibility details")
            prices.append(dict(category=category, fare=amount, eligibility=condition or None))
        if [p["category"] for p in prices] != PASSENGERS:
            raise ValueError("Missing or unexpected passenger category")
        rows.append(dict(ticket=title, prices=prices))
    return rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("data", choices=("timetable", "fares"))
    parser.add_argument("--json", action="store_true")
    url = TIMETABLE
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.data == "fares":
            url = FARES
        page = nzfetch.fetch_text(url, allowed_hosts={"encountermaria.com.au"}, timeout=12, max_bytes=500_000, same_page=True)
        if "</html>" not in page or single(r'<meta property="og:url" content="([^"]+)"', page) != url:
            raise ValueError("Incomplete or unexpected ferry page")
        empty_page.no_next_page(page)
        stamp = single(r'<meta property="article:modified_time" content="([^"]+)"', page)
        if datetime.fromisoformat(stamp).tzinfo is None:
            raise ValueError("Missing modification offset")
        rows = timetable(page) if args.data == "timetable" else fares(page)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(timezone="Australia/Hobart", listed=len(rows), returned=len(rows), paging_complete=True,
                    warning=NOTE)
        if args.data == "fares":
            meta.update(currency="AUD", scope="Return ferry tickets only. Parks pass required separately.")
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Unverified ferry data: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"{OWNER} | Modified {stamp} | Australia/Hobart\n{NOTE}")
            if args.data == "fares":
                print("AUD |", meta["scope"])
                for row in rows:
                    print(row["ticket"])
                    for p in row["prices"]:
                        print(p["category"], p["fare"], p["eligibility"] or "")
            else:
                for row in rows:
                    print(row["season"], row["operating_days"], "To " + row["to"], *row["departures"], sep=" | ")
            print(url, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
