#!/usr/bin/env python3
"""Read annual Code 1 ambulance response times from Report on Government Services."""
import argparse
from datetime import datetime
import html
import io
import json
from pathlib import Path
import re
import sys
import unicodedata
from xml.etree import ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.pc.gov.au/ongoing/report-on-government-services/health/ambulance-services/"
OWNER = "Productivity Commission"
CREDIT = "Source: based on Productivity Commission data. CC BY 4.0 for Commission material."
OPTIONS = dict(timeout=20, max_bytes=4_000_000, allowed_hosts={"www.pc.gov.au", "assets.pc.gov.au"})
STATES = "NSW VIC QLD WA SA TAS ACT NT".split()
STATE_COLUMNS = tuple("MNOPQRST")
STATE_NAMES = {
    "new south wales": "NSW", "victoria": "VIC", "queensland": "QLD", "western australia": "WA",
    "south australia": "SA", "tasmania": "TAS", "australian capital territory": "ACT",
    "northern territory": "NT",
}
NOTE = ("Code 1 emergency incidents. Minutes to arrival of first responding ambulance resource. "
        "Start times differ by jurisdiction. See comparability notes. Historical figures only.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Normalise input only, preserving the labels published in the workbook."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def jurisdiction(value):
    name = plain(value)
    return STATE_NAMES.get(name, name.upper())


def download(url):
    body, _, final = nzfetch.fetch_bytes(url, **OPTIONS)
    if final != url:
        raise ValueError("Unexpected redirect from report or workbook")
    return body


def worksheet(body):
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        def xml(path):
            if z.getinfo(path).file_size > 4_000_000:
                raise ValueError("Oversized workbook component")
            return ET.fromstring(z.read(path))

        book = xml("xl/workbook.xml")
        targets = {r.attrib["Id"]: r.attrib["Target"] for r in xml("xl/_rels/workbook.xml.rels")}
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t"))
                   for s in xml("xl/sharedStrings.xml")]
        sheet, = [s for s in book.findall(".//{*}sheet") if s.get("name") == "Table 11A.5"]
        rid, = [v for k, v in sheet.items() if k.endswith("}id")]
        rows = []
        for line in xml("xl/" + targets[rid]).findall(".//{*}row"):
            row = {}
            for cell in line.findall("{*}c"):
                value = cell.findtext("{*}v")
                if value is None:
                    continue
                column = re.fullmatch(r"([A-Z]+)\d+", cell.attrib["r"])[1]
                if cell.get("t") == "e" and column in STATE_COLUMNS:
                    value = "Spreadsheet error " + value
                elif cell.get("t") == "s" and value.isdecimal():
                    value = strings[int(value)]
                elif cell.get("t", "n") != "n" or not value:
                    raise ValueError("Unexpected response cell")
                if column in row:
                    raise ValueError("Duplicate column")
                row[column] = " ".join(value.split())
            if row:
                rows.append(row)
        return rows


def release(page, today):
    label, = re.findall(r"PART E, SECTION 11: RELEASED ON (\d{1,2} [A-Z]+ \d{4})</p>", page)
    released = datetime.strptime(label, "%d %B %Y").date()
    if released > today:
        raise ValueError("Future Report on Government Services")
    link, = set(re.findall(r'href="(https://assets\.pc\.gov\.au/\d{4}-\d{2}/rogs-'
                           rf'{released.year}-parte-section11-ambulance-services-data-tables(?:_\d+)?\.xlsx)[?"]', page))
    return released, link, (today - released).days > 550


def parse(rows, state, report_year):
    title, header, *body = rows
    if (title["A"] != "Table 11A.5" or not title["K"].startswith("Ambulance services response times")
            or header["L"] != "Unit"):
        raise ValueError("Unexpected response time table")
    columns = {header[k].split()[0].upper(): k for k in STATE_COLUMNS}
    if set(columns) != set(STATES):
        raise ValueError("Changed state columns")
    data = {f"{y}-{(y+1)%100:02d}": [] for y in range(report_year - 2, report_year - 12, -1)}
    area = percentile = None
    notes = {}
    footnote = None
    for row in body:
        key = row.get("A", "")
        if key == "Source:":
            break
        if re.fullmatch(r"\([a-z]\)", key):
            if key in notes:
                raise ValueError("Repeated table note")
            footnote = key
            notes[key] = row["C"]
        elif footnote:
            notes[footnote] += " " + row["C"]
        elif key in ("90th percentile", "50th percentile"):
            percentile = int(key[:2])
            area = None
        elif key.startswith("Capital city "):
            percentile = None
        elif row.get("B") in ("Capital city", "Statewide"):
            area = row["B"]
        elif percentile:
            if row["L"] != "min." or not area:
                raise ValueError("Unexpected unit or geography")
            value = row.get(columns[state], "")
            minutes = None
            if re.fullmatch(r"\d+(?:\.\d+)?", value):
                raw = float(value)
                if abs(raw - round(raw, 1)) > 1e-8 or not raw < float("inf"):
                    value = "Unexpected precision: " + value
                else:
                    minutes = round(raw, 1)
            data[row["C"]].append(dict(area=area, percentile=percentile, minutes=minutes,
                                       marker=None if minutes is not None else value or "missing"))
        elif row.get("L") == "min.":
            raise ValueError("Unknown response series")
    else:
        raise ValueError("Missing source row")
    refs = set(re.findall(r"\([a-z]\)", " ".join([title["K"], *header.values()])))
    if not refs or not refs <= notes.keys():
        raise ValueError("Missing table notes")
    for result in data.values():
        expected = {(area, p) for area in ("Capital city", "Statewide") for p in (50, 90)}
        if len(result) != 4 or {(r["area"], r["percentile"]) for r in result} != expected:
            raise ValueError("Missing or repeated response time")
    return data, notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("state", type=jurisdiction, choices=STATES, help="state or territory name or abbreviation")
    parser.add_argument("--year", help="financial year YYYY-YY, default latest")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = download(URL).decode("utf-8")
        release_date, link, old = release(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        rows = worksheet(download(link))
        data, notes = parse(rows, args.state, release_date.year)
        year = next(iter(data)) if args.year is None else plain(args.year).replace(" ", "-")
        if year not in data:
            raise InputError("Choose financial year " + ", ".join(data))
        results = data[year]
        times = {(r["area"], r["percentile"]): r["minutes"] for r in results}
        for area in ("Capital city", "Statewide"):
            median, p90 = times[area, 50], times[area, 90]
            if median is not None and p90 is not None and p90 < median:
                raise ValueError(f"{args.state} {year} {area} 90th percentile below median")
        skipped = [dict(area=r["area"], percentile=r["percentile"], reason=r["marker"])
                   for r in results if r["minutes"] is None and r["marker"] not in ("na", "..")]
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=next(iter(data)))
        coverage = next((note for note in notes.values() if note.startswith(args.state + ":")
                         and "reports response times for the period" in note and year[:4] in note), None)
        meta.update(workbook=link, released=release_date.isoformat(), financial_year=year,
                    state=args.state, table="11A.5", notes=notes, warning=NOTE + (" Report over 550 days old." if old else ""),
                    total=len(results), returned=len(results), paging_complete=True,
                    skipped=skipped, skipped_count=len(skipped),
                    coverage_note=coverage, partial=bool(coverage) or any(r["minutes"] is None for r in results))
        if len(skipped) == len(results):
            meta["returned"] = 0
            return error_envelope(6, "No readable response times for selected jurisdiction and year", meta)
        return result_envelope(results, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError,
            OverflowError, StopIteration, zipfile.BadZipFile, RuntimeError, zlib.error, EOFError) as exc:
        return error_envelope(6, f"Cannot verify Report on Government Services ambulance table: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
        for skip in data["meta"].get("skipped", []):
            print("Skipped time", skip, file=sys.stderr)
    else:
        meta = data["meta"]
        print(CREDIT, meta["workbook"], "released", meta["released"], "retrieved", meta["retrieved_at"])
        print(meta["state"], meta["financial_year"], "Table 11A.5", meta["total"], "rows.", meta["warning"])
        if meta["partial"]:
            print("Partial:", meta["coverage_note"] or "Unknown times in table")
        if meta["skipped_count"]:
            print("Unreadable times", meta["skipped_count"], "shown with their markers below")
        for r in data["results"]:
            print(r["area"], f'p{r["percentile"]}', r["marker"] or r["minutes"], sep=" | ")
        for label, note in meta["notes"].items():
            print(label, note)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
