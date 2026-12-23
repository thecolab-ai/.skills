#!/usr/bin/env python3
"""Read recreational entry or camping fee schedules from Explore Parks WA."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://exploreparks.dbca.wa.gov.au/"
PAGES = {"entry": "park-entry-fees", "camping": "camping-fees"}
OWNER = "WA Department of Biodiversity, Conservation and Attractions"
NOTICE = "Explore Parks WA. Private non-commercial use only, unaltered with acknowledgement."
AWST = timezone(timedelta(hours=8), "AWST")
AMOUNT = r"\$\d+(?:\.\d{2})?"


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def elements(tag, body):
    start = rf"<{tag}\b[^>]*>"
    matches = re.findall(start + rf"(.*?)</{tag}>", body, re.S)
    if not matches or len(matches) != len(re.findall(start, body)) or len(matches) != body.count(f"</{tag}>"):
        raise ValueError(f"Missing or incomplete {tag} in fee schedule")
    return matches


def one(pattern, body):
    value, = re.findall(pattern, body, re.S)
    if not text(value):
        raise ValueError("Missing fee condition")
    return value


def grid(markup):
    rows = []
    for row in elements("tr", markup):
        cells = [text(c) for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)]
        if len(cells) != len(re.findall(r"<t[dh]\b", row)) or not cells:
            raise ValueError("Incomplete fee cells")
        rows.append(cells)
    return rows


def entry(body, meta):
    listing, fees = elements("table", body)
    parks = [dict(region=region, park=name) for region, name in grid(listing)]
    if not all(r["region"] and r["park"] for r in parks) or len({r["park"] for r in parks}) != len(parks):
        raise ValueError("Missing region or duplicate park")
    groups = re.findall(r'<td rowspan="(\d+)"[^>]*>(.*?)</td>', listing, re.S)
    expected = []
    for count, region in groups:
        if not 1 <= int(count) <= len(parks):
            raise ValueError("Invalid regional park count")
        expected.extend([text(region)] * int(count))
    if not groups or expected != [r["region"] for r in parks]:
        raise ValueError("Park rows disagree with regional totals")
    intro = one(r"(<p>Entry fees apply at .*?)<p>See the table below", body)
    rules = [text(p) for p in re.findall(r"<(?:p|li)>(.*?)</(?:p|li)>", intro, re.S)]
    if len(rules) < 4 or not any("exception" in r for r in rules) or not any("walk or cycle" in r for r in rules):
        raise ValueError("Missing entry conditions")
    exceptions = one(r"different fee structure are:</p>\s*<ul>(.*?)</ul>", body)
    special = [text(item) for item in elements("li", exceptions)]
    if len(special) < 3 or not all("Park" in item for item in special):
        raise ValueError("Incomplete special entry rules")
    campers = one(r"<h2[^>]*>\s*Entry fees for campers\s*</h2>\s*</div>\s*<div[^>]*>(.*?)</div>", body)
    rules.extend(text(p) for p in elements("p", campers))
    meta.update(parks_listed=parks, park_count=len(parks), conditions=rules, exceptions=special)
    header, *rows = grid(fees)
    if header != ["", "Standard", "Concession"] or len(rows) != 3:
        raise ValueError("Changed entry fee table")
    result = []
    for (vehicle, regular, concession), expected, unit in zip(
            rows, ("Standard vehicle", "Large vehicle", "Motorcycle"), (" per vehicle", " per person", "")):
        if not vehicle.startswith(expected) or not re.fullmatch(AMOUNT + unit, regular):
            raise ValueError("Unexpected entry category or amount")
        if not (re.fullmatch(AMOUNT + unit, concession) or (not unit and concession == "N/A")):
            raise ValueError("Unexpected concession amount")
        result.append(dict(vehicle=vehicle, standard=regular, concession=concession))
    return result


def camping(body, meta):
    table, = elements("table", body)
    header, *rows = grid(table)
    if header != ["Campground", "Adult (16 years and older)", "Concession", "Child (6-15 years)"]:
        raise ValueError("Changed camping age bands or columns")
    intro = one(r"(<p>Camping fees apply at .*?)</div>", body)
    campers = one(r"<h3>Park entry fees for campers</h3>(.*?)</div>", body)
    rules = [text(p) for p in elements("p", intro) + elements("p", campers)]
    if not all(key in " ".join(rules) for key in ("per person per night", "5 years", "separately")):
        raise ValueError("Missing camping fee conditions")
    meta.update(conditions=rules, columns=header)
    if not rows or rows.pop() != ["Camping at Mitchell Falls Campground", "", "", ""]:
        raise ValueError("Missing Mitchell Falls schedule reference")
    if len(rows) != 6 or len({row[0] for row in rows}) != len(rows):
        raise ValueError("Changed camping schedule")
    result = []
    for name, adult, concession, child in rows:
        if not name or not all(re.fullmatch(AMOUNT, v) for v in (adult, concession, child)):
            raise ValueError("Missing camping category or amount")
        result.append(dict(campground=name, adult=adult, concession=concession, child=child))
    special = one(r"<h3>Mitchell Falls Campground(?:&nbsp;|\s)*</h3>.*?<ul>(.*?)</ul>", body)
    rates = [text(item) for item in elements("li", special)]
    for rate, prefix in zip(rates, ("Standard adult", "Family 1", "Family 2"), strict=True):
        if not rate.startswith(prefix) or not re.search(AMOUNT + r" (?:per person, )?per night$", rate):
            raise ValueError("Changed Mitchell Falls rate")
    result.append(dict(campground="Mitchell Falls Campground", rates=rates))
    return result


def parse(page, command, now):
    if "</html>" not in page or 'rel="next"' in page or "\ufffd" in page:
        raise ValueError("Incomplete or paged fee schedule")
    body, = elements("main", page)
    stamp = one(r"Page last updated\s+(\d{1,2}(?:st|nd|rd|th) [A-Za-z]+, \d{4})", body)
    modified = datetime.strptime(re.sub(r"(?<=\d)(st|nd|rd|th) ", " ", stamp), "%d %B, %Y").date()
    age = (now.astimezone(AWST).date() - modified).days
    if age < 0:
        raise ValueError("Fee page date is in the future")
    meta = provenance(ROOT + PAGES[command], OWNER, licence=NOTICE, latest_data=modified.isoformat(),
                      retrieved_at=now.isoformat())
    rows = (entry if command == "entry" else camping)(body, meta)
    warning = "Published recreational fees only. Effective dates and individual eligibility unknown."
    if age > 365:
        warning = "Page over one year old. Current fees unknown. " + warning
    meta.update(total=len(rows), paging_complete=True, currency="AUD", warning=warning)
    return result_envelope(rows, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("schedule", choices=PAGES)
    parser.add_argument("--json", action="store_true")
    meta = provenance(ROOT + "fees", OWNER, licence=NOTICE)
    try:
        args = parser.parse_args(argv)
        url = ROOT + PAGES[args.schedule]
        meta = provenance(url, OWNER, licence=NOTICE)
        page = nzfetch.fetch_text(url, allowed_hosts={"exploreparks.dbca.wa.gov.au"}, timeout=15, max_bytes=500_000)
        return parse(page, args.schedule, datetime.now(timezone.utc))
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Unverified Explore Parks WA fees: {exc}", meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, meta["source_url"], meta["latest_data"], meta["retrieved_at"], sep=" | ")
        print(NOTICE, meta["warning"])
        print(*meta["conditions"], *meta.get("exceptions", []), sep="\n")
        print(f'{meta["total"]} categories, AUD')
        print(" | ".join(meta.get("columns", ["Vehicle", "Standard", "Concession"])))
        for row in data["results"]:
            if "rates" in row:
                print(row["campground"], *row["rates"], sep="\n")
            else:
                print(" | ".join(row.values()))
        if "parks_listed" in meta:
            print(f'{meta["park_count"]} parks listed. Check exceptions separately.')
            for row in meta["parks_listed"]:
                print(row["region"], row["park"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
