#!/usr/bin/env python3
"""Canonical Python CLI for hamilton-tauranga-parking."""
from __future__ import annotations

import argparse
import re
from datetime import datetime
from html import unescape
from pathlib import Path
from urllib.parse import urlsplit
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SOURCE_URL = "https://www.tauranga.govt.nz/council/fees-and-charges/parking-fees"
LICENCE = "© respective city council. Personal, informational and non-commercial use only."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


SOURCES = {
    "tauranga": ("Tauranga City Council", SOURCE_URL),
    "hamilton": ("Hamilton City Council", "https://hamilton.govt.nz/parking-and-transport/parking/parking-charges"),
}
ZONE = "Pacific/Auckland"
FACILITIES = [
    ("Garden Place Car Park (Monday to Friday)", 8), ("Garden Place Car Park (Weekends)", 4),
    ("Garden Place Car Park (Overnight)", 4), ("Meteor Car Park", 4), ("Museum Car Park", 3),
    ("Opoia Paa Car Park", 1),
]
STREETS = 21
WITHDRAWN = re.compile(r"<(?:del|strike|s|template)\b|<[^>]*(?:\bhidden\b|display\s*:\s*none|line-through)", re.I)


def text(value):
    return " ".join(unescape(re.sub("<[^>]+>", " ", value)).split())


def require(valid, label):
    if not valid:
        raise ValueError(f"Missing or changed {label}. Prices unknown")


def table(html, count, merged=False):
    require("rowspan" not in html and ("colspan" not in html or (
        merged and html.count('colspan="2"') == html.count("colspan") == 1)), "merged cells")
    lines = re.findall(r"<tr\b[^>]*>.*?</tr>", html, re.S)
    require(len(lines) == count == html.count("<tr") == html.count("</tr>"), "row count")
    rows = []
    for line in lines:
        cells = [text(s) for s in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", line, re.S)]
        require(len(cells) == len(re.findall(r"<t[dh]\b", line)) == len(re.findall(r"</t[dh]>", line)), "cells")
        if WITHDRAWN.search(line):
            cells = []
        rows.append(cells)
    return rows


def group(title, columns, rows, notes):
    require(rows and all(len(row) == len(columns) and all(row) for row in rows), title)
    return dict(section=title, columns=columns, rows=rows, notes=notes)


def rates(title, rows, skipped, width=2, label=""):
    good = []
    for pos, row in enumerate(rows, 1):
        if (len(row) == width and row[0] and label in row[0]
                and all(re.fullmatch(r"\$\d+(?:\.\d{2})?|Free", x) for x in row[1:])):
            good.append(row)
        else:
            name = row[0] if row and row[0] else f"row {pos}"
            skipped.append(f"{title} / {name}")
    return good


def tauranga(page, tables, today):
    year = today.year - int(today.month < 7)
    period = f"{year}/{(year+1)%100:02d}"
    effective = f"1 July {year}"
    require(len(tables) == 3 and f"Parking fees as of {effective}" in text(page)
            and "inclusive of GST, unless otherwise stated" in text(page), "Tauranga fee year")
    skipped = []
    first = table(tables[0], 31)
    out = []
    for start, end, name in [(0, 5, "Off street paid parking area"),
                             (6, 16, "On street paid parking area - CBD"),
                             (17, 27, "On street paid parking area – Expanded")]:
        require(first[start] == [name, period] and len(first[end]) == 2 and not first[end][1], name)
        rows = first[start + 1:end]
        notes = first[end][0]
        require("20 minutes or less" in notes and "free" in notes and "weekend" in notes, "free periods")
        if start == 0:
            require("Haumaru" in notes and "public holidays" in notes, "off-street conditions")
        label = "maximum daily charge" if start == 0 else "hours"
        rows = rates(name, rows, skipped, label=label)
        out.append(group(name, ["Area or duration", period], rows, notes))
    require(first[28] == ["Contractors only", period], "contractor boundary")
    building = table(tables[1], 13)
    require(all(building[i] for i in (10, 11, 12)), "building conditions")
    require(building[0] == ["Parking buildings - casual", "Elizabeth St Building " + period,
                             "Spring St Building " + period], "building charges")
    notes = " ".join(r[0] for r in building[-2:])
    require(all(row[1:] == ["", ""] for row in building[-2:])
            and all(k in notes for k in ("weekends", "public holidays", "20 minutes or less", "vary carparking"))
            and building[10][0].startswith("Overnight"), "building conditions")
    rows = rates(building[0][0], building[1:11], skipped, width=3)
    out.append(group(building[0][0], ["Duration", *building[0][1:]], rows, notes))
    return out, effective, ["GST inclusive unless stated otherwise. Charges may vary."], skipped


def hamilton(page, tables, today):
    skipped = []
    updated, = re.findall(r"Last updated\s*<span>([^<]+)</span>", page)
    stamp = datetime.strptime(updated, "%d %B %Y").date()
    require(stamp <= today and len(tables) == 1 + len(FACILITIES), "Hamilton page date or tables")
    street = table(tables[0], 3, merged=True)
    require('colspan="2"' in tables[0].split("<tr")[-1], "all-day rate span")
    require(street[0] == ["", "2 hours", "Additional time", "Operating times"]
            and street[1][:1] == ["Hourly parking"] and street[2][:1] == ["All-day parking"], "street headings")
    out = []
    if (len(street[1]) == 4 and street[1][1] == "Free" and street[1][3]
            and re.fullmatch(r"\$\d+ per hour", street[1][2])):
        out.append(group("On-street parking charges in the central city", ["Type", *street[0][1:]], [street[1]], None))
    else:
        skipped.append("Hourly parking")
    _, section = re.split(r"<h2\b[^>]*>\s*All-day paid parking\s*</h2>", page)
    listing, off = re.split(r"<h2\b[^>]*>\s*Off-street parking charges\s*</h2>", section)
    streets = re.findall(r"<li\b[^>]*>.*?</li>", listing, re.S)
    require(len(streets) == STREETS == listing.count("<li>") and len(set(map(text, streets))) == STREETS, "street list")
    if len(street[2]) == 3 and street[2][2] and re.fullmatch(r"\$\d+(?:-\$\d+)? per day", street[2][1]):
        valid = []
        for pos, item in enumerate(streets, 1):
            entry = text(item)
            if not WITHDRAWN.search(item) and re.fullmatch(r"[^$]+\$\d+(?:\.\d{2})?", entry):
                valid.append([entry])
            else:
                street_name = entry.partition("$")[0].rstrip(" -")
                skipped.append(f"All-day parking / {street_name or pos}")
        out.append(group(street[2][0], ["Street and daily charge"], valid, " | ".join(street[2][1:])))
    else:
        skipped.append("All-day parking")
    intro, *parts = re.split(r"<h3\b[^>]*>(.*?)</h3>", off, flags=re.S)
    conditions = text(intro)
    require("entire stay" in conditions and "daytime rate" in conditions and "DRP" in conditions
            and "surcharge" in text(off), "overnight and payment notes")
    require(len(parts) >= len(FACILITIES) * 2, "car park sections")
    for i, (name, count) in enumerate(FACILITIES):
        title, body = parts[2*i:2*i+2]
        before, sep, after = body.partition("<table")
        require(text(title) == name and sep and after.startswith(tables[i+1]), name)
        if "Overnight" in name:
            rows = table(tables[i+1], count)
            require(all(len(r) == 2 for r in rows), name)
            require([r[0] for r in rows] == ["Rate", "Entry time", "Exit time", "Duration"], name)
            if not all(row[1] for row in rows[1:]):
                skipped.append(name)
                continue
            if not rates(name, rows[:1], skipped):
                continue
            out.append(group(name, ["Condition", "Value"], rows, conditions))
        else:
            header, *rows = table(tables[i+1], count+1)
            require(header == ["Duration", "Rate"] and ("Operating hours" in text(before)
                    or "Paid parking applies" in text(before)), name)
            rows = rates(name, rows, skipped)
            if rows:
                out.append(group(name, header, rows, text(before)))
    warnings = ["Page update only. Effective dates unknown. Payment surcharges may apply.",
                "Garden Place overnight entry and operating hours may conflict. Preserve both as printed."]
    # Preserve the council's qualifications about electronic payment methods.
    for paragraph in re.findall(r"<p\b[^>]*>.*?</p>", off, re.S):
        if WITHDRAWN.search(paragraph):
            continue
        note = text(paragraph)
        if (("PayWave" in note and "PayMyPark" in note)
                or "applicable surcharges" in note or "Touch n Go payments" in note):
            warnings.append(note)
    if (today - stamp).days > 365:
        warnings.append("Page over a year old. Rates may be stale.")
    require(out, "readable Hamilton charges")
    return out, updated, warnings, skipped


def parse(page, city, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("</html>" in page and not re.search(r'rel="next"|\ufffd', page, re.I), "page")
    tables = re.findall(r"<table\b(.*?)</table>", page, re.S)
    require(len(tables) == page.count("<table") == page.count("</table>"), "table markup")
    return (hamilton if city == "hamilton" else tauranga)(page, tables, today)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("city", choices=SOURCES)
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["tauranga"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.city]
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={urlsplit(url).hostname}, timeout=15)
        require(final == url, "parking page URL")
        rows, date, warnings, skipped = parse(body.decode("utf-8"), args.city, datetime.now(NZ).date())
        if skipped:
            warnings.append(f"Skipped {len(skipped)} unreadable charges: " + " | ".join(skipped))
        meta = provenance(url, owner, licence=LICENCE, latest_data=date)
        meta.update(total=len(rows), paging_complete=True, currency="NZD", time_zone=ZONE,
                    date_kind="page update" if args.city == "hamilton" else "effective date",
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    warnings=warnings, coverage="Casual charges on the council page. No live prices or availability.")
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if "--json" in argv:
            meta = provenance(url, owner, licence=LICENCE)
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({url})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(owner, LICENCE, "NZD | Pacific/Auckland", meta["date_kind"] + " " + date,
              meta["coverage"], *warnings, sep="\n")
        for r in rows:
            print(r["section"], " | ".join(r["columns"]), sep="\n")
            for row in r["rows"]:
                print(" | ".join(row))
            if r["notes"]:
                print(r["notes"])
        print(url, "retrieved", meta["retrieved_at"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
