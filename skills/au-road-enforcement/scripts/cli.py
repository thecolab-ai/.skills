#!/usr/bin/env python3
"""Read annual roadside testing counts from the National Road Safety Data Hub."""
import argparse
from datetime import datetime
import html
import io
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET
import unicodedata
import zipfile
import zlib
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "datahub.roadsafety.gov.au"
URL = f"https://{HOST}/driver-behaviour/police-enforcement"
OWNER = "National Road Safety Data Hub"
CREDIT = "© Commonwealth of Australia. No dataset licence specified."
OPTIONS = dict(timeout=15, max_bytes=2_000_000, allowed_hosts={HOST})
STATES = "ACT NSW NT QLD SA TAS VIC WA".split()
STATE_NAMES = {
    "australian capital territory": "ACT", "new south wales": "NSW", "northern territory": "NT",
    "queensland": "QLD", "south australia": "SA", "tasmania": "TAS", "victoria": "VIC",
    "western australia": "WA",
}
FILES = {
    "alcohol_drug_tests": ("breath_tests_conducted", "drug_tests_conducted"),
    "positive_breath_tests": ("positive_breath_tests",),
    "positive_drug_tests": ("positive_drug_tests",),
}
WARNING = ("Counts by reporting year. Missing means unknown. Positives may use fines or charges as proxies. "
           "Coverage differs across measures. Do not infer positivity rates. Drug testing can be targeted.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def state_code(text):
    name = plain(text)
    return STATE_NAMES.get(name, name.upper())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def release(page, today):
    stamp, = re.findall(r"Release date:\s*(\d+ [A-Za-z]+ \d{4})", page)
    period, = re.findall(r"Reference period:\s*(\d{4}) to (\d{4})", page)
    start, end = map(int, period)
    date = datetime.strptime(stamp, "%d %b %Y").date()
    if not (date <= today and 2000 <= start <= end == date.year - 1):
        raise ValueError("Future or inconsistent annual police release")
    links = {}
    for key in FILES:
        path, = set(re.findall(rf'href="(/sites/default/files/documents/police_enforcement_{end}_'
                               rf'{key}_annual(?:_\d+)?\.xlsx)"', page))
        links[key] = f"https://{HOST}{path}"
    return date.isoformat(), range(start, end + 1), links


def sheet(body, end):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        if sum(x.file_size for x in archive.infolist()) > 10_000_000:
            raise ValueError("Oversized workbook")
        names = ET.fromstring(archive.read("xl/workbook.xml")).findall(".//{*}sheet")
        if len(names) != 2 or not names[1].get("name", "").startswith(f"police_enforcement_{end}"):
            raise ValueError("Unexpected police enforcement worksheet")
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t"))
                   for s in ET.fromstring(archive.read("xl/sharedStrings.xml"))]
        root = ET.fromstring(archive.read("xl/worksheets/sheet2.xml"))
    lines = root.findall(".//{*}row")
    if not lines or not re.fullmatch(rf"A1:[A-Z]{len(lines)}", root.find("{*}dimension").attrib["ref"]):
        raise ValueError("Incomplete police enforcement worksheet")
    result = []
    for i, line in enumerate(lines, 1):
        try:
            result.append(read_row(line, strings, i))
        except (ValueError, IndexError):
            # Keep the worksheet position for reporting. Never shift cells.
            result.append([])
    return result


def read_row(line, strings, i):
    row = []
    for cell in line.findall("{*}c"):
        v = cell.findtext("{*}v")
        if v is None and cell.get("t", "n") == "n" and row:
            continue  # trailing formatting
        if cell.get("r") != f"{chr(65+len(row))}{i}" or v is None or cell.find("{*}f") is not None:
            raise ValueError("Shifted or missing police data cell")
        if cell.get("t") == "s" and v.isdecimal():
            v = strings[int(v)]
        elif cell.get("t", "n") != "n":
            raise ValueError("Unexpected cell type")
        row.append(v)
    return row


def collect(rows, key, years):
    header = ["YEAR", "JURISDICTION", "METRIC"]
    if key == "positive_drug_tests":
        header.append("BEST_DETECTION_METHOD")
    header.append("COUNT")
    if not rows or rows[0] != header:
        raise ValueError(f"Changed {key} headers")
    counts, positions, skipped = {}, {}, []
    for pos, row in enumerate(rows[1:], 2):
        label = f"{key} row {pos}"
        if len(row) != len(header):
            skipped.append(f"{label}: unreadable or shifted cells")
            continue
        year, state, metric, *flags, count = row
        label += f" ({year} {state} {metric})"
        if (flags not in ([], ["Yes"]) or not re.fullmatch(r"[0-9]{4}", year)
                or int(year) not in years or state not in STATES or metric not in FILES[key]):
            skipped.append(f"{label}: unrecognised series")
            continue
        index = (int(year), state, metric)
        if index in positions:
            if counts.pop(index, None) is not None:
                skipped.append(f"{positions[index]}: duplicate")
            skipped.append(f"{label}: duplicate")
            continue
        positions[index] = label
        if not re.fullmatch(r"[0-9]{1,15}", count):
            skipped.append(f"{label}: unreadable count")
            continue
        counts[index] = int(count)
    if not counts:
        raise ValueError(f"No usable {key} records")
    for metric in FILES[key]:
        if {y for y, _, m in counts if m == metric} != set(years):
            raise ValueError(f"Missing annual series for {metric}")
    return counts, skipped


def table_text(cell):
    # Do not combine a withdrawn value and its replacement into a new number.
    if re.search(r"<(?:del|s|strike)\b", cell, re.I):
        return ""
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", cell)).split())


def national_counts(page, year, skipped):
    """Read the Hub's own national series without summing incomplete state rows."""
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", re.sub(
        r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S), re.S)
    series = {}
    for table in tables:
        rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
        cells = [tuple(table_text(cell) for cell in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S))
                 for row in rows]
        if cells:
            series.setdefault(cells[0], []).extend(row for row in cells[1:] if row and row[0] == str(year))
    values = {}
    for key, title, rate in (
            ("breath_tests_conducted", "Random breath tests conducted", "Positive RBT result (%)"),
            ("drug_tests_conducted", "Roadside drug tests conducted", "Positive roadside drug result (%)")):
        matches = series.get(("Year", title, rate), [])
        if (len(matches) == 1 and len(matches[0]) == 3
                and re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{3}){0,3}|[0-9]{4,12}", matches[0][1])):
            values[key] = int(matches[0][1].replace(",", ""))
        else:
            values[key] = None
            skipped.append(f"National table {title} ({year}): missing or unverified")
    return dict(year=year, **values)


def read(url):
    body, _, final = nzfetch.fetch_bytes(url, **OPTIONS)
    if final.removesuffix("/") != url:
        raise ValueError("Unexpected enforcement data redirect")
    return body


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--state", type=state_code, choices=STATES, help="state or territory name or abbreviation")
    parser.add_argument("--year", type=int, help="reporting year, default latest")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = read(URL).decode("utf-8")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        released, years, links = release(page, today)
        year = args.year if args.year is not None else years[-1]
        if year not in years:
            raise InputError(f"Choose a year from {years[0]} to {years[-1]}")
        counts, skipped = {}, []
        for key, link in links.items():
            body = read(link)
            values, bad = collect(sheet(body, years[-1]), key, years)
            counts.update(values)
            skipped.extend(bad)
        results = []
        for state in [args.state] if args.state else STATES:
            values = {m: counts.get((year, state, m)) for group in FILES.values() for m in group}
            results.append(dict(year=year, state=state, **values,
                                unknown=[m for m, n in values.items() if n is None]))
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=str(years[-1]))
        if not args.state:
            meta["national"] = national_counts(page, year, skipped)
        meta.update(skipped=skipped, skipped_count=len(skipped), release_date=released, workbooks=links, warning=WARNING,
                    partial=bool(skipped) or any(r["unknown"] for r in results), paging_complete=True,
                    total=len(STATES), returned=len(results))
        if (today - datetime.fromisoformat(released).date()).days > 550:
            meta["warning"] += " Release over 550 days old. Newer figures may exist."
        return result_envelope(results, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError,
            zipfile.BadZipFile, RuntimeError, zlib.error, EOFError) as exc:
        return error_envelope(6, f"Cannot verify police release or workbook: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, CREDIT, URL, "released", meta["release_date"], "retrieved", meta["retrieved_at"])
        print(meta["returned"], "of", meta["total"], "jurisdictions.", meta["warning"])
        if meta["skipped"]:
            print("Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        if "national" in meta:
            national = meta["national"]
            breath, drug = (national[m] if national[m] is not None else "unknown"
                            for m in FILES["alcohol_drug_tests"])
            print(f"Australia {national['year']} | Breath tests {breath} | Drug tests {drug}")
        print("Year | State | Breath tests | Drug tests | Positive breath | Positive drug")
        for r in data["results"]:
            print(r["year"], r["state"], *("unknown" if r[m] is None else r[m]
                  for group in FILES.values() for m in group), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
