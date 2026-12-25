#!/usr/bin/env python3
"""Read Health NZ's three-month childhood immunisation coverage workbook."""
import argparse
from datetime import datetime
import html
import io
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.healthnz.govt.nz"
FILES = "static.info.content.health.nz"
URL = "https://www.healthnz.govt.nz/about-us/health-data/data-sets-and-collections/immunisation-data-and-statistics/immunisation-coverage"
OWNER = "Health New Zealand | Te Whatu Ora"
NOTICE = ("Three-month cohort only. May be outdated. NZ calendar dates. National total includes "
          "unassigned addresses. Suppressed cells are unknown. Groups can overlap.")
AGES = {6: "6 months", 8: "8 months", 12: "12 months", 18: "18 months", 24: "24 months",
        54: "54 months", 60: "5 years"}
GROUPS = ["Total", "Māori", "Pacific", "Asian", "European or Other", "Non-Māori",
          "Non-Pacific", "Non-Māori Non-Pacific"]
REGIONS = {"Northern", "Te Manawa Taki", "Te Waipounamu", "Central"}
DISTRICTS = {"Auckland", "Bay of Plenty", "Canterbury", "Capital and Coast", "Counties Manukau",
             "Hawke's Bay", "Hutt Valley", "Lakes", "MidCentral", "Nelson Marlborough", "Northland",
             "South Canterbury", "Southern", "Tairāwhiti", "Taranaki", "Waikato", "Wairarapa",
             "Waitematā", "West Coast", "Whanganui"}
NATIONAL = "National total"
COLUMNS = [*'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'AA']


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def resolve(value, names):
    for name in names:
        if plain(name) == plain(value.strip()):
            return name
    raise Invalid("Choose from " + ", ".join(sorted(names)))


def report(page):
    if "</html>" not in page:
        raise ValueError("Incomplete report index")
    empty_page.whole_list(page)
    label, = re.findall(r"<h3>3-month reporting period ending ([^<]+)</h3>", page)
    end = datetime.strptime(label, "%d %B %Y").date()
    if end > datetime.now(NZ).date() or (end.month, end.day) not in [(3, 31), (6, 30), (9, 30), (12, 31)]:
        raise ValueError("Invalid quarter end")
    section, = re.findall(r"3-month \(quarterly\) report downloads(.*?)12-month report downloads", page, re.S)
    first = re.search(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', section, re.S)
    if not first or not first.group(1).startswith(f"https://{FILES}/docs/") or not first.group(1).endswith(".xlsx"):
        raise ValueError("Quarterly workbook link changed")
    if not html.unescape(first.group(2)).strip().endswith(end.strftime("to %B %Y")):
        raise ValueError("Latest workbook and index disagree")
    return end, first.group(1)


def worksheet(data):
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        if sum(item.file_size for item in book.infolist()) > 16000000:
            raise ValueError("Oversized workbook")
        def xml(path):
            return ET.fromstring(book.read("xl/" + path))
        sheet, = xml("workbook.xml").findall('.//{*}sheet[@name="Ethnicity"]')
        rel = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
        target, = [r.attrib["Target"] for r in xml("_rels/workbook.xml.rels") if r.get("Id") == rel]
        if not re.fullmatch(r"worksheets/sheet\d+\.xml", target):
            raise ValueError("Unexpected worksheet")
        strings = ["".join(t.text or "" for t in s.iterfind(".//{*}t")) for s in xml("sharedStrings.xml")]
        rows = {}
        for row in xml(target).iterfind(".//{*}row"):
            number = int(row.attrib["r"])
            if number in rows:
                raise ValueError("Repeated row")
            cells = rows[number] = {}
            for cell in row.iterfind("{*}c"):
                value = cell.findtext("{*}v")
                if value is None:
                    continue
                column = cell.attrib["r"].rstrip("0123456789")
                if column in cells or cell.attrib["r"] != column + str(number):
                    raise ValueError("Invalid cell")
                if cell.get("t") == "e":
                    value = ""
                if cell.get("t") == "s":
                    if not value.isdigit():
                        raise ValueError("Invalid shared string")
                    value = strings[int(value)]
                cells[column] = value.strip()
        return rows


def measures(values):
    if values == ["n/s"] * 3:
        return None, None, None, True
    eligible, fully = map(int, values[:2])
    fraction = float(values[2])
    if not (0 <= fully <= eligible and eligible > 0 and 0 <= fraction <= 1):
        raise ValueError("Unverified counts or rate")
    return eligible, fully, round(fraction * 100, 8), False


def parse(rows, end, group, warnings=None):
    title = rows[1]["A"]
    date_match = re.fullmatch(r"Quarterly childhood immunisation coverage by milestone age and ethnicity, "
                              r"Q[1-4] \d\d-\d\d \(1 (\w+) - (\d+ \w+ \d{4})\), Data extracted on ([\d/]+)", title)
    start_month = end.replace(month=end.month - 2, day=1).strftime("%B")
    if not date_match or date_match.group(1) != start_month or date_match.group(2) != end.strftime("%d %B %Y"):
        raise ValueError("Unverified reporting period")
    extracted = datetime.strptime(date_match.group(3), "%d/%m/%Y").date()
    if not end <= extracted <= datetime.now(NZ).date():
        raise ValueError("Invalid extraction date")
    expected = ["Milestone Age", "District of residence", "Region"]
    expected += ["# Eligible", "# Fully immunised", "% Fully immunised"] * len(GROUPS)
    if ([rows[15][c] for c in COLUMNS[3::3]] != GROUPS
            or [rows[16][c] for c in COLUMNS] != expected):
        raise ValueError("Unexpected groups or measures")
    readable = 0
    results = {}
    for number, row in rows.items():
        if number < 17 or not row:
            continue
        if set(row) - set(COLUMNS):
            raise ValueError("Unexpected data columns")
        age, area, region = row["A"], row["B"], row["C"]
        if (age, area) in results or (region != area if area in REGIONS | {NATIONAL} else region not in REGIONS):
            raise ValueError("Duplicate or misplaced area")
        for index, name in enumerate(GROUPS):
            offset = 3 + 3 * index
            try:
                fields = measures([row.get(c, "") for c in COLUMNS[offset:offset + 3]])
                readable += 1
            except ValueError:
                fields = (None, None, None, None)
                if warnings is not None:
                    warnings.append(f"Row {number}, {age}, {area}, {name}: incomplete or invalid figures, unknown")
            if name == group:
                eligible, fully, percent, suppressed = fields
        results[age, area] = dict(milestone=age, area=area, region=region, group=group, eligible=eligible,
                                  fully_immunised=fully, percent_fully_immunised=percent, suppressed=suppressed)
    if not readable:
        raise ValueError("No readable measures")
    if set(results) != {(age, area) for age in AGES.values() for area in REGIONS | DISTRICTS | {NATIONAL}}:
        raise ValueError("Changed age or area coverage")
    return extracted.isoformat(), results


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--area", default=NATIONAL, help="district or region of residence (default National total)")
    parser.add_argument("--months", type=int, choices=AGES)
    parser.add_argument("--group", default="Total", help="ethnicity column (default Total)")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        area = resolve(args.area, REGIONS | DISTRICTS | {NATIONAL})
        group = resolve(args.group, GROUPS)
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=3000000, same_page=True)
        end, url = report(page)
        data, _, _ = nzfetch.fetch_bytes(url, allowed_hosts=[FILES], timeout=20, max_bytes=2000000, same_page=True)
        warnings = []
        extracted, table = parse(worksheet(data), end, group, warnings)
        rows = [table[age, area] for key, age in AGES.items() if args.months in (None, key)]
        meta = provenance(URL, OWNER, latest_data=end.isoformat(),
                          licence="© Health NZ or Crown. CC BY 4.0 with exclusions. Filtered and reformatted.")
        meta.update(workbook=url, quarter_end=end.isoformat(), extracted=extracted, notice=NOTICE,
                    total=len(rows), returned=len(rows), paging_complete=True)
        result = result_envelope(rows, meta)
        if warnings:
            result["warnings"] = warnings
            meta["partial"] = True
        return result
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, IndexError, OverflowError, ET.ParseError, zipfile.BadZipFile,
            RuntimeError, EOFError, OSError) as exc:
        return error_envelope(6, f"Could not verify quarterly coverage ({exc}). Check Health NZ.", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "| quarter ending", meta["quarter_end"], "| extracted", meta["extracted"], "| rows", meta["total"])
        print(NOTICE)
        for warning in data.get("warnings", []):
            print(warning)
        for row in data["results"]:
            value = ("unknown" if row["suppressed"] is None else "suppressed" if row["suppressed"] else
                     f"{row['fully_immunised']} fully immunised of {row['eligible']} eligible ({row['percent_fully_immunised']}%)")
            print(row["milestone"], row["area"], row["group"], value, sep=" | ")
        print(meta["licence"], meta["workbook"], URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
