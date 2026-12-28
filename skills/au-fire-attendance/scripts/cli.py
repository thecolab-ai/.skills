#!/usr/bin/env python3
"""Read annual fire service attendance counts from Report on Government Services."""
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

URL = "https://www.pc.gov.au/ongoing/report-on-government-services/emergency-management/emergency-services/"
OWNER = "Productivity Commission"
CREDIT = "Source: based on Productivity Commission data. CC BY 4.0 for Commission material."
OPTIONS = dict(timeout=20, max_bytes=4_000_000, allowed_hosts={"www.pc.gov.au", "assets.pc.gov.au"})
STATES = "NSW VIC QLD WA SA TAS ACT NT AU".split()
NOTE = ("Reported primary incidents, financial year ending June. Reporting scope differs. "
        "Major fires may count as single incidents. Categories overlap and include totals. "
        "Do not add rows. Read table notes before comparing. na means unavailable.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


STATE_NAMES = {
    "new south wales": "NSW", "victoria": "VIC", "queensland": "QLD",
    "western australia": "WA", "south australia": "SA", "tasmania": "TAS",
    "australian capital territory": "ACT", "northern territory": "NT",
    "australia": "AU", "aust": "AU",
}


def state_code(value):
    name = plain(value)
    return STATE_NAMES.get(name, name.upper())


def financial_year(value):
    match = re.fullmatch(r"(20[0-9]{2})[ /]([0-9]{2}|20[0-9]{2})", plain(value))
    if not match or not str(int(match[1]) + 1).endswith(match[2]):
        raise InputError("Use a financial year such as 2023-24")
    return f"{match[1]}-{match[2][-2:]}"


def download(url):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **OPTIONS)
    if final != url:
        raise ValueError("Unexpected report redirect")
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
        sheet, = [s for s in book.findall(".//{*}sheet") if s.get("name") == "Table 9A.6"]
        rid, = [v for k, v in sheet.items() if k.endswith("}id")]
        rows = []
        for line in xml("xl/" + targets[rid]).findall(".//{*}row"):
            row = {}
            for cell in line.findall("{*}c"):
                value = cell.findtext("{*}v")
                if not value:  # Both an absent <v> and <v/> are blank cells.
                    continue
                column = re.fullmatch(r"([A-Z]+)\d+", cell.attrib["r"])[1]
                if cell.get("t") == "s" and value.isdecimal():
                    value = strings[int(value)]
                elif cell.get("t", "n") not in ("n", "e"):
                    raise ValueError("Unexpected incident cell")
                if column in row:
                    raise ValueError("Duplicate column")
                row[column] = " ".join(value.split())
            if row:
                rows.append(row)
        return rows


def release(page, today):
    label, = re.findall(r"PART D, SECTION 9: RELEASED ON (\d{1,2} [A-Z]+ \d{4})</p>", page)
    released = datetime.strptime(label, "%d %B %Y").date()
    if released > today:
        raise ValueError("Future Report on Government Services")
    link, = set(re.findall(r'href="(https://assets\.pc\.gov\.au/\d{4}-\d{2}/rogs-'
                           rf'{released.year}-partd-section9-emergency-services-data-tables(?:_\d+)?\.xlsx)[?"]', page))
    return released, link, (today - released).days > 550


def parse(rows, state, report_year):
    title, header, *body = rows
    if (title["A"] != "Table 9A.6" or not title["K"].startswith("Reported fires and other primary incidents")
            or header["L"] != "Unit"):
        raise ValueError("Unexpected attendance table")
    columns = {header[k].split()[0].upper(): k for k in "MNOPQRSTU"}
    columns["AU"] = columns.pop("AUST")
    if set(columns) != set(STATES):
        raise ValueError("Changed state columns")
    data, notes = {}, {}
    period = footnote = section = parent = landscape = None
    for row in body:
        key = row.get("A", "")
        if key == "Source:":
            break
        if re.fullmatch(r"\([a-z]\)", key):
            footnote = key
            if key in notes:
                raise ValueError("Repeated table note")
            notes[key] = row["C"]
        elif footnote:
            notes[footnote] += " " + row["C"]
        elif key:
            if key in data or not re.fullmatch(r"20\d\d-\d\d", key):
                raise ValueError("Invalid financial year")
            period = key
            data[period] = []
            section = parent = landscape = None
        elif row.get("L") == "rate":
            if landscape is None or parent != landscape["category"]:
                raise ValueError("Unexpected rate group")
            label = row["D"]
            rates = landscape["rates"]
            if label not in ("Per 100,000 people (h)", "Per 100,000 hectares") or label in rates:
                raise ValueError("Unexpected or duplicate landscape fire rate")
            raw = row.get(columns[state], "")
            value = float(raw) if re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]+)?", raw) else None
            if value is not None and abs(value - round(value, 1)) < 1e-8:
                rates[label] = dict(value=round(value, 1), marker=None)
            else:
                rates[label] = dict(value=None, marker=raw or "missing")
        elif "L" in row:
            if row["L"] != "no." or period is None:
                raise ValueError("Unexpected attendance unit or missing year")
            level, = [c for c in "BCD" if c in row]
            if level == "C":
                parent = row["C"]
            if level == "D" and not parent:
                raise ValueError("Missing fire category")
            label = row[level]
            group = parent if level == "D" else section if level == "C" else None
            value = row.get(columns[state], "")
            count = int(value) if re.fullmatch(r"[0-9]{1,10}", value) else None
            if label == "Total fires, other emergencies and incidents":
                group = None
            data[period].append(dict(category=label, group=group, count=count,
                                     marker=None if count is not None else value or "missing"))
            if label == "Landscape fires (bush and grass)":
                landscape = data[period][-1]
                landscape["rates"] = {}
        elif set(row) == {"B"}:
            section = row["B"]
            parent = None
        elif not row.get("C", "").startswith("na Not available"):
            raise ValueError("Unrecognised attendance row")
    else:
        raise ValueError("Missing end of table")
    expected = [f"{y}-{(y+1)%100:02d}" for y in range(report_year - 2, report_year - 12, -1)]
    if list(data) != expected or not all(f"({c})" in notes for c in "abcdefgh"):
        raise ValueError("Missing reporting years or footnotes")
    reference = None
    for results in data.values():
        labels = [(r["group"], r["category"]) for r in results]
        # Table 9A.6 has 19 count rows per year, excluding the rate row.
        if (len(labels) < 19 or len(labels) != len(set(labels)) or not any(r["count"] is not None for r in results)
                or not any("Per 100,000 people (h)" in r.get("rates", {}) for r in results)
                or not any(x.startswith("Structure fires") for _, x in labels)
                or not {"Total fires", "Total fires, other emergencies and incidents", "Road crash rescue incidents",
                        "Landscape fires (bush and grass)", "System initiated false alarms"} <= {x for _, x in labels}
                or (reference is not None and reference != labels)):
            raise ValueError("Incomplete or inconsistent incident categories")
        reference = labels
    return data, notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("state", type=state_code, choices=STATES, help="AU for national figures")
    parser.add_argument("--year", help="financial year YYYY-YY, default latest")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        selected = financial_year(args.year) if args.year is not None else None
        page = download(URL).decode("utf-8")
        release_date, link, old = release(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        rows = worksheet(download(link))
        data, notes = parse(rows, args.state, release_date.year)
        year = selected or next(iter(data))
        if year not in data:
            raise InputError("Choose financial year " + ", ".join(data))
        results = data[year]
        skipped = [r["category"] for r in results if r["marker"] not in (None, "na")]
        skipped.extend(f"{r['category']} | {label}" for r in results
                       for label, rate in r.get("rates", {}).items() if rate["marker"] not in (None, "na"))
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=next(iter(data)))
        meta.update(workbook=link, released=release_date.isoformat(), financial_year=year,
                    state=args.state, table="9A.6", notes=notes, warning=NOTE + (" Report over 550 days old." if old else ""),
                    total=len(results), returned=len(results), paging_complete=True,
                    skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                    unknown_counts=sum(r["count"] is None for r in results))
        return result_envelope(results, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError,
            OverflowError, StopIteration, zipfile.BadZipFile, RuntimeError, zlib.error, EOFError) as exc:
        return error_envelope(6, f"Cannot verify Report on Government Services fire table: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(CREDIT, meta["workbook"], "released", meta["released"], "retrieved", meta["retrieved_at"])
        print(meta["state"], meta["financial_year"], "Table 9A.6", meta["total"], "count rows.", meta["warning"])
        if meta["partial"]:
            print("Skipped", meta["skipped_count"], "unreadable observations", *meta["skipped"], sep=" | ")
        for r in data["results"]:
            print(r["group"] or "", r["category"], r["marker"] or r["count"], sep=" | ")
            for label, rate in r.get("rates", {}).items():
                print(r["category"], label, rate["marker"] or rate["value"], sep=" | ")
        for label, note in meta["notes"].items():
            print(label, note)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
