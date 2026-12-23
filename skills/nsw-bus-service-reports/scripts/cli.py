#!/usr/bin/env python3
"""Read monthly NSW bus cancellations, untracked trips, complaints and driver vacancies."""
import argparse
from datetime import date, datetime, timedelta, timezone
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Transport for NSW"
HOST = "opendata.transport.nsw.gov.au"
URL = "https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=greater-sydney-outer-metropolitan-bus-service-performance-data"
BASE = "https://opendata.transport.nsw.gov.au/data/dataset/874aa503-80e0-4335-8ef1-5ffcd5269197/resource/"
UID = "6eb716e3-c6a1-4061-9dfd-17e5778c5710"
ZONE = "Australia/Sydney"
COLUMNS = "ABCDEFGHIJK"
HEADINGS = ["Month", "OTR", "% of services cancelled", "Untracked trips", "Complaints per 100K",
            "Driver Vacancies", "Most recent month", "Region", "Mode", "FY", "Year"]
NOTE = ("Monthly reporting regions as coded in BusData. Cancellation and untracked percentages refer "
        "to timetabled services at the first transit stop. Untracked does not imply cancelled. "
        "Complaints per 100,000 boardings. Driver vacancies are counts. No individual operator or trip data.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def workbook(body):
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        if sum(f.file_size for f in z.infolist()) > 4000000:
            raise ValueError("Unexpected workbook size")
        book = ET.fromstring(z.read("xl/workbook.xml"))
        if ([s.get("name") for s in book.find("{*}sheets")] != ["BusData"]
                or book.find("{*}workbookPr").get("date1904", "0") != "0"):
            raise ValueError("Unexpected sheets or date system")
        strings = ["".join(el.itertext()).strip() for el in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    rows = []
    for row in sheet.findall(".//{*}row"):
        number = row.attrib["r"]
        cells = {}
        for cell in row:
            value = cell.findtext("{*}v")
            if value is None and len(cell) == 0:
                continue
            key = cell.attrib["r"]
            if not re.fullmatch(r"[A-Z]+" + re.escape(number), key) or key in cells:
                raise ValueError("Invalid cell reference")
            kind = cell.get("t", "n")
            if cell.find("{*}f") is not None or kind not in ("s", "n") or value is None:
                raise ValueError("Missing or unsupported cell")
            elif kind == "s":
                if not value.isdigit():
                    raise ValueError("Invalid text reference")
                value = strings[int(value)]
            cells[key] = value
        if cells:
            rows.append((number, cells))
    return rows


def index(day):
    return day.year * 12 + day.month


def percent(value):
    ratio = float(value)
    if not 0 <= ratio <= 1:
        raise ValueError("Missing or invalid proportion")
    return round(ratio * 100, 6)


def parse(rows, args, current, meta):
    if rows[0] != ("1", dict(zip((c + "1" for c in COLUMNS), HEADINGS))):
        raise ValueError("Unexpected BusData columns")
    data = {"GS": {}, "ROM": {}}
    flags = {k: [] for k in data}
    blanks = {k: [] for k in data}
    for number, cells in rows[1:]:
        values = {k[:-len(number)]: v for k, v in cells.items()}
        region = values["H"]
        first = date(1899, 12, 30) + timedelta(days=int(values["A"]))
        month = first.isoformat()[:7]
        if (first.day != 1 or str(first.year) != values["K"] or values["I"] != "Bus"
                or region not in data or month in data[region] or month in blanks[region]):
            raise ValueError("Unexpected or duplicate reporting month")
        if set(values) == set("AHIJK"):
            blanks[region].append(month)
            continue
        if set(values) != set(COLUMNS) or values["G"] not in ("0", "1") or first > current:
            raise ValueError("Partial or future reporting row")
        complaints = float(values["E"])
        vacancies = int(values["F"])
        if not 0 <= complaints < float("inf") or vacancies < 0:
            raise ValueError("Invalid complaint rate or vacancy count")
        if values["G"] == "1":
            flags[region].append(month)
        data[region][month] = dict(region=region, month=month, worksheet_row=int(number),
                                   cancelled_percent=percent(values["C"]), untracked_percent=percent(values["D"]),
                                   complaints_per_100k_boardings=complaints, driver_vacancies=vacancies)
    months = sorted(data["GS"])
    if not months or months != sorted(data["ROM"]):
        raise ValueError("Missing regional coverage")
    latest = months[-1]
    end = date.fromisoformat(latest + "-01")
    start = date.fromisoformat(months[0] + "-01")
    if (len(months) != index(end) - index(start) + 1 or any(v != [latest] for v in flags.values())
            or any(m <= latest for group in blanks.values() for m in group)):
        raise ValueError("Missing periods or inconsistent latest flags")
    if args.month is not None and args.month not in months:
        raise Invalid(f"Use YYYY-MM from {months[0]} through {latest}")
    selected = months if args.all else [args.month or latest]
    results = [data[region][m] for m in selected for region in data if not args.region or args.region == region]
    warning = NOTE
    if index(current) - index(end) > 2:
        warning += " Possibly stale. Latest figures are more than two months behind."
    meta.update(latest_data=latest, first_month=months[0], timezone=ZONE, total=len(months) * len(data),
                returned=len(results), paging_complete=True, warning=warning, blank_months_excluded=blanks)
    return result_envelope(results, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", choices=("GS", "ROM"))
    period = parser.add_mutually_exclusive_group()
    period.add_argument("--month", help="YYYY-MM, default latest flagged month")
    period.add_argument("--all", action="store_true", help="return the full reported series")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        package = nzfetch.fetch_json(URL, timeout=16, max_bytes=300000, allowed_hosts={HOST})
        uid = UID
        record, = (r for r in package["result"]["resources"] if r["id"] == uid)
        url = record["url"]
        if (package["success"] is not True or record["format"] != "XLSX"
                or not re.fullmatch(re.escape(BASE + uid) + r"/download/[A-Za-z0-9_-]+\.xlsx", url)):
            raise ValueError("Changed resource metadata")
        modified = datetime.fromisoformat(record["last_modified"]).date()
        if modified > datetime.now(timezone.utc).date():
            raise ValueError("Future resource date")
        meta.update(source_url=url, catalogue_url=URL, file_modified=str(modified))
        body, _, _ = nzfetch.fetch_bytes(url, timeout=16, max_bytes=1000000, allowed_hosts={HOST})
        meta["retrieved_at"] = provenance(URL, OWNER)["retrieved_at"]
        if len(body) != record["size"]:
            raise ValueError("Incomplete or changed download size")
        return parse(workbook(body), args, datetime.now(ZoneInfo(ZONE)).date(), meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Sydney time zone data", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError,
            zipfile.BadZipFile, ET.ParseError, RuntimeError) as exc:
        return error_envelope(6, f"Cannot verify bus performance workbook: {exc}", meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, data["meta"]["source_url"])
        print("{returned} of {total} region-months | Australia/Sydney | latest {latest_data} | "
              "file {file_modified} | retrieved {retrieved_at}\n{warning}".format(**data["meta"]))
        for r in data["results"]:
            print("{month} {region} | cancelled {cancelled_percent}% | untracked {untracked_percent}% | "
                  "complaints per 100K boardings {complaints_per_100k_boardings} | "
                  "driver vacancies {driver_vacancies} | BusData row {worksheet_row}".format(**r))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
