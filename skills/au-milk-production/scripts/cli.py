#!/usr/bin/env python3
"""Read monthly milk production from Dairy Australia's national workbook."""
import argparse
import calendar
from datetime import datetime
import io
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

PAGE = "https://www.dairyaustralia.com.au/en/industry-reports/production-and-sales-statistics"
OWNER = "Dairy Australia"
HOST = "assets.dairyaustralia.com.au"
REGIONS = {"nsw": "New South Wales", "vic": "Victoria", "qld": "Queensland",
           "sa": "South Australia", "wa": "Western Australia", "tas": "Tasmania", "au": "Australia"}
COLUMNS = [("K", "O", "S"), ("T", "X", "Y"), ("AD", "AI", "AJ"), ("AO", "AS", "AV"),
           ("BA", "BF", "BQ"), ("BR", "BS", "BT"), ("BV", "BX", "BY")]
NOTE = ("Million litres, July–June seasons. Changes are percent versus the same period a year earlier. "
        "Voluntary processor figures subject to revision.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def xml(archive, path):
    if archive.namelist().count(path) != 1 or archive.getinfo(path).file_size > 5_000_000:
        raise ValueError("Missing, repeated or oversized workbook part")
    raw = archive.read(path)
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ValueError("Unexpected XML declarations")
    return ET.fromstring(raw)


def sheet(body):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        if [p for p in archive.namelist() if re.fullmatch(r"xl/worksheets/[^/]+\.xml", p)] != [
                "xl/worksheets/sheet1.xml"]:
            raise ValueError("Expected one worksheet")
        strings = ["".join(si.itertext()).strip() for si in xml(archive, "xl/sharedStrings.xml")]
        doc = xml(archive, "xl/worksheets/sheet1.xml")
    cells = {}
    for c in doc.findall(".//{*}sheetData/{*}row/{*}c"):
        coord = c.attrib["r"]
        if int(re.fullmatch(r"[A-Z]+(\d+)", coord)[1]) > 35:
            continue
        v = c.findtext("{*}v")
        if c.find("{*}f") is not None or coord in cells:
            raise ValueError(f"Unexpected formula or duplicate {coord}")
        if v is None:
            continue
        if c.get("t") == "s" and v.isdigit():
            value = strings[int(v)]
            if value:
                cells[coord] = value
        elif c.get("t", "n") == "n" and math.isfinite(float(v)):
            cells[coord] = float(v)
        else:
            raise ValueError(f"Unexpected cell {coord}")
    return cells


def report(page):
    label, = re.findall(r"<h2>Milk Production Reports</h2><p>[^<]*Latest addition ([A-Za-z]+ \d{4})\.</p>"
                        r"<h3>National</h3>", page)
    issue = datetime.strptime(label, "%B %Y").date()
    start = issue.year - (issue.month < 7)
    links = re.findall(r'href="(https://assets\.dairyaustralia\.com\.au/api/public/content/'
                       r'National-Milk-Production-Data-Year-to-Date-[^"]+)"', page)
    url, = links
    if not re.fullmatch(r".*/National-Milk-Production-Data-Year-to-Date-"
                        + f"{start}-{(start+1)%100:02}" + r"(?:\?v=[0-9a-f]+)?", url):
        raise ValueError("Unexpected workbook season or URL")
    return issue, start, url


def parse(cells, issue, start):
    prior = f"{(start-1)%100:02}/{start%100:02}"
    season = f"{start%100:02}/{(start+1)%100:02}"
    if (cells["AC2"], cells["AC4"], cells["AC6"]) != (
            "Milk Production Report", season + " by State", "(Million Litres)"):
        raise ValueError("Changed report season or units")
    rows = []
    for region, columns in zip(REGIONS.values(), COLUMNS, strict=True):
        if (cells[columns[0]+"9"] != region
                or [cells[c+"10"] for c in columns] != [prior, season, "Var %"]):
            raise ValueError("State or year columns changed")
        sums = [0., 0.]
        for k in range(12):
            month = (k+6) % 12 + 1
            date = issue.replace(year=start+(month < 7), month=month)
            row = 11 + 2*k
            if cells[f"G{row}"] != calendar.month_name[month] or cells[f"I{row+1}"] != "YTD":
                raise ValueError("Changed month or YTD label")
            if date > issue:
                if any(c+str(i) in cells for i in [row, row+1] for c in columns[1:]):
                    raise ValueError("Workbook contains figures beyond page edition")
                continue
            result = dict(region=region, month=date.isoformat()[:7])
            for i, prefix in ((row, "month"), (row+1, "ytd")):
                last, current, change = [cells[c+str(i)] for c in columns]
                if not all(type(v) is float for v in (last, current, change)) or min(last, current) <= 0:
                    raise ValueError("Unexpected production values")
                if not math.isclose(current / last - 1, change, abs_tol=0.00001):
                    raise ValueError("Volume and published change disagree")
                if i == row:
                    sums[0] += last
                    sums[1] += current
                elif max(abs(sums[0]-last), abs(sums[1]-current)) > 0.001:
                    raise ValueError("Monthly volumes and YTD disagree")
                result[prefix+"_million_litres"] = round(current, 3)
                result[prefix+"_prior_million_litres"] = round(last, 3)
                result[prefix+"_change_pct"] = round(change * 100, 2)
            rows.append(result)
    for row in range(11, 11 + 2 * (len(rows) // len(REGIONS))):
        for i in (0, 1):
            values = [cells[columns[i]+str(row)] for columns in COLUMNS]
            if abs(sum(values[:-1]) - values[-1]) > 0.001:
                raise ValueError("State volumes disagree with national volume")
    return rows


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", choices=REGIONS, type=str.lower)
    parser.add_argument("--month", help="YYYY-MM in current report, default latest")
    parser.add_argument("--json", action="store_true")
    meta = provenance(PAGE, OWNER)
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(PAGE, timeout=15, max_bytes=1_500_000, allowed_hosts={"www.dairyaustralia.com.au"}, same_page=True)
        issue, start, url = report(page)
        today = datetime.now(ZoneInfo("Australia/Melbourne")).date()
        if issue >= today.replace(day=1):
            raise ValueError("Future or incomplete report month")
        body, _, _ = nzfetch.fetch_bytes(url, timeout=15, max_bytes=750_000, allowed_hosts={HOST}, same_page=True)
        rows = parse(sheet(body), issue, start)
        target = args.month if args.month is not None else issue.isoformat()[:7]
        matches = [r for r in rows if r["month"] == target
                   and (not args.region or r["region"] == REGIONS[args.region])]
        if not matches:
            raise Invalid(f"Use YYYY-MM between {start}-07 and {issue.isoformat()[:7]}")
        meta = provenance(PAGE, OWNER, licence="Copyright Dairy Australia Limited", latest_data=issue.isoformat()[:7])
        end = issue.replace(day=calendar.monthrange(issue.year, issue.month)[1])
        meta.update(workbook_url=url, season=f"{start}/{start+1}", total=len(rows), returned=len(matches),
                    stale=(today-end).days > 80, paging_complete=True, note=NOTE)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError,
            zipfile.BadZipFile, RuntimeError, zlib.error, EOFError) as exc:
        return error_envelope(6, f"Cannot verify national milk report: {exc}", meta)


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(OWNER, PAGE, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "monthly rows through", m["latest_data"],
              "(stale)" if m["stale"] else "", NOTE)
        print("Region | Month | Monthly | Prior | Change % | YTD | Prior YTD | Change %")
        for r in data["results"]:
            print(*r.values(), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
