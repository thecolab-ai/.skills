#!/usr/bin/env python3
"""Read DOC's Lake Taupō district trout licence fees and definitions."""
import argparse
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.doc.govt.nz/parks-and-recreation/"
URL = ROOT + "places-to-go/central-north-island/places/taupo-trout-fishery/other-pages/licences/"
ANNOUNCEMENT = ROOT + "buy-a-taupo-fishing-licence-online/"
ZONE = "Pacific/Auckland"
CATEGORIES = {
    "24-hour": ["Adult", "Child"],
    "week": ["Adult", "Non-resident"],
    "whole-season": ["Adult", "Senior", "Non-resident", "Family (allows for up to four children)", "Child"],
}
TERMS = ["Family", "Family licence", "Senior", "Child", "Non-resident", "Partner"]
NOTE = ("Fee date unknown. DOC advertises the season separately. NZD assumed, GST included. "
        "Lake Taupō district only. Excludes Fish & Game areas and separate Lake Rotoaira licences.")


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(html):
    return " ".join(unescape(re.sub("<[^>]+>", " ", html)).split())


def fetch(url):
    page = nzfetch.fetch_text(url, allowed_hosts={"www.doc.govt.nz"}, max_bytes=500_000, timeout=20)
    if (not page.rstrip().endswith("</html>") or "\ufffd" in page
            or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Incomplete or paged source")
    return page


def season(page, now):
    start = now.year if now.month >= 7 else now.year - 1
    expected = f"{start}/{(start + 1) % 100:02d}"
    advertised = re.findall(r"(\d{4}/\d{2}) Taupō fishing season licences are available now\.", clean(page))
    if advertised != [expected]:
        raise ValueError("Absent, stale or future season announcement")
    return advertised[0]


def fees(page):
    before, _, section = page.partition("<h2>Fishing licence fees</h2>")
    table, _, definitions = section.partition("<h3>Definitions for licence categories</h3>")
    definitions, end, _ = definitions.partition("<h2>Contact</h2>")
    if (not end or "valid from 1 July to 30 June each year" not in clean(before)
            or "do not cover Fish & Game areas" not in clean(before)
            or "no longer need a Taupō fishing licence to fish at Lake Rotoaira." not in clean(before)
            or not clean(table).startswith("Licences for the Taupō district are available in the following "
                                           "categories (all GST-inclusive)")
            or table.count("<table") != 1 or table.count("</table>") != 1):
        raise ValueError("Changed scope, season, tax or fees section")
    entries = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    count = sum(1 + len(names) for names in CATEGORIES.values())
    if (len(entries) != count or table.count("<tr") != count
            or table.count("<td") != 2 * count - len(CATEGORIES) or "<th>" in table):
        raise ValueError("Incomplete or changed fee table")
    rows = []
    for period, names in CATEGORIES.items():
        if clean(entries.pop(0)).casefold() != period + " licence":
            raise ValueError("Unrecognised licence period")
        for name in names:
            cells = [clean(cell) for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", entries.pop(0), re.S)]
            if len(cells) != 2 or cells[0] != name or not re.fullmatch(r"\$[1-9]\d*\.\d\d", cells[1]):
                raise ValueError("Missing or changed category or fee")
            rows.append(dict(period=period, category=name, fee_nzd=cells[1][1:]))
    parts = re.split(r"<li><strong>([^<]+)</strong>", definitions)
    if parts[1::2] != TERMS or not definitions.strip().endswith("</ul>"):
        raise ValueError("Changed category definitions")
    meanings = {key: clean(value) for key, value in zip(TERMS, parts[2::2])}
    if any(not value.startswith("means") or not value.endswith(".") for value in meanings.values()):
        raise ValueError("Incomplete definition")
    return rows, meanings


def read(argv):
    meta = provenance(URL, "Department of Conservation", licence="Crown copyright, CC BY 4.0")
    meta.update(season_source=ANNOUNCEMENT, fee_date=None, note=NOTE, timezone=ZONE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--period", choices=CATEGORIES)
        parser.add_argument("--category", choices=["adult", "child", "senior", "non-resident", "family"])
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        rows, meanings = fees(fetch(URL))
        announcement = fetch(ANNOUNCEMENT)
        current = season(announcement, datetime.now(ZoneInfo(ZONE)))
        meta.update(advertised_season=current, season_dates="1 July to 30 June",
                    definitions=meanings, total=len(rows), paging_complete=True)
        picked = [row for row in rows if (not args.period or args.period == row["period"])
                  and (not args.category or args.category == row["category"].split()[0].casefold())]
        if not picked:
            raise InputError("DOC lists no fee for this combination. Eligibility unknown.")
        meta["returned"] = len(picked)
        return result_envelope(picked, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing New Zealand time zone data", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Invalid DOC licence data: {exc}", meta)


def main(argv):
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"DOC | {URL} | retrieved {meta['retrieved_at']} | {meta['licence']}")
        print(f"{meta['advertised_season']} ({meta['season_dates']}, {ZONE}) | {ANNOUNCEMENT}")
        print(f"{meta['returned']} of {meta['total']} fees | {NOTE}")
        for row in data["results"]:
            print(f"{row['period']} | {row['category']} | NZD {row['fee_nzd']}")
        for name, meaning in meta["definitions"].items():
            print(name, meaning)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
