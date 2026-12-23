#!/usr/bin/env python3
"""Read NSW TrainLink monthly regional passenger journeys by service."""
import argparse
from datetime import datetime, timezone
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
URL = "https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=nsw-trainlink-regional-train-and-coaches-statistics"
UID = "5dcb73a9-74b6-4ede-99a2-3cedbd2071e8"
BASE = f"https://{HOST}/data/dataset/fd1a5dbd-af2d-45ef-a3ac-49723135aa32/resource/{UID}/download/"
ZONE = "Australia/Sydney"
NOTE = ("Estimated passenger trips. Figures can change after refunds and alterations. "
        "0-10 is a published range. Blank cells are unknown. No service or seat availability information.")
MONTHS = "July August September October November December January February March April May June".split()


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def workbook(body):
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        if sum(f.file_size for f in z.infolist()) > 8000000:
            raise ValueError("Unexpected workbook size")
        book = ET.fromstring(z.read("xl/workbook.xml"))
        first = book.find("{*}sheets")[0]
        rid = first.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
        links = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        target, = (r.get("Target") for r in links if r.get("Id") == rid)
        if first.get("name") != "Passenger Journeys" or target != "worksheets/sheet1.xml":
            raise ValueError("Passenger Journeys sheet changed")
        strings = ["".join(el.itertext()).strip() for el in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    rows = {}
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
                value = None
            elif kind == "s":
                if not value.isdigit():
                    raise ValueError("Invalid text reference")
                value = strings[int(value)]
            cells[key] = value
        if number in rows:
            raise ValueError("Repeated row")
        rows[number] = cells
    return rows


def column(index):
    label = ""
    while index:
        index, remainder = divmod(index-1, 26)
        label = chr(65+remainder) + label
    return label


def dates(years, headings):
    if [headings[k] for k in ("A2", "B2", "C2")] != ["Train", "Service Name", "Service Description"]:
        raise ValueError("Changed service headings")
    mapping = {}
    for year in range(2021, 2021+len(years)):
        start = 4 + len(mapping)
        if years[column(start)+"1"] != f"{year}/{str(year+1)[2:]}":
            raise ValueError("Unexpected financial year")
        for offset, name in enumerate(MONTHS):
            col = column(start+offset)
            if headings[col+"2"] != name:
                raise ValueError("Misaligned month")
            mapping[col] = f"{year + (offset >= 6)}-{(offset+6)%12+1:02d}"
    if not mapping or headings[column(4+len(mapping))+"2"] != "FY Total" or len(headings) != len(mapping)+4:
        raise ValueError("Changed month coverage")
    return mapping


def parse(rows, args, current, meta):
    mapping = dates(rows["1"], rows["2"])
    train_total, = (int(n) for n, cells in rows.items() if cells.get("B"+n) == "Total")
    coach_total, = (int(n) for n, cells in rows.items() if cells.get("C"+n) == "Total")
    if (not 3 < train_total < coach_total-1 or rows[str(train_total+1)]["A"+str(train_total+1)] != "Coach"
            or rows[str(coach_total+1)]["B"+str(coach_total+1)] != "Grand Total" or len(rows) != coach_total+1):
        raise ValueError("Missing or shifted service boundaries")
    available = set()
    services = {}
    for n in range(3, coach_total):
        if n == train_total:
            continue
        mode = "Train" if n < train_total else "Coach"
        number = str(n)
        cells = rows[number]
        code = cells["B"+number]
        if not code or code.casefold() in services or ("A"+number in cells and n != train_total+1):
            raise ValueError("Missing, repeated or unexpected service")
        values = {}
        for col, month in mapping.items():
            value = cells.get(col + number, "")
            if value is None or value and not (value == "0-10" or value.isascii() and value.isdigit()):
                raise ValueError("Unrecognised monthly trip count")
            if value:
                available.add(month)
            values[month] = (value or None, col+number)
        services[code.casefold()] = (code, mode, cells.get("C"+number) or None, values)
    if not available or max(available) > current:
        raise ValueError("Empty or future data")
    latest = max(available)
    selected = args.month if args.month is not None else latest
    if selected not in available:
        raise Invalid(f"No reporting column with figures for that month. Use YYYY-MM through {latest}")
    first = datetime.strptime(latest, "%Y-%m")
    now = datetime.strptime(current, "%Y-%m")
    warning = NOTE
    if 12*(now.year-first.year) + now.month-first.month > 2:
        warning += " Possibly stale release more than two months behind."
    if selected == current:
        warning += " Current month may be incomplete."
    results = []
    for code, mode, description, values in services.values():
        if args.service and args.service.casefold() != code.casefold():
            continue
        if args.text and args.text.casefold() not in (description or "").casefold():
            continue
        value, key = values[selected]
        results.append(dict(service=code, mode=mode, description=description, month=selected,
                            trip_label=value, estimated_trips=int(value) if value and value.isdigit() else None,
                            cell=key))
    meta.update(latest_data=latest, month=selected, timezone=ZONE, warning=warning,
                total=len(services), returned=len(results), paging_complete=True)
    if not results:
        raise Invalid("No matching service or description in this workbook")
    return result_envelope(results, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    query = parser.add_mutually_exclusive_group(required=True)
    query.add_argument("--service", type=str.strip, help="exact published service code")
    query.add_argument("--text", type=str.strip, help="part of service description")
    parser.add_argument("--month", help="YYYY-MM, default latest reported across services")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if not (args.service or args.text):
            raise Invalid("Provide a service code or description fragment")
        package = nzfetch.fetch_json(URL, timeout=16, max_bytes=300000, allowed_hosts={HOST})
        record, = (r for r in package["result"]["resources"] if r["id"] == UID)
        url = record["url"]
        if (package["success"] is not True or record["format"] != "XLSX"
                or not re.fullmatch(re.escape(BASE) + r"[A-Za-z0-9_-]+\.xlsx", url)):
            raise ValueError("Changed resource metadata")
        modified = datetime.fromisoformat(record["last_modified"]).date()
        if modified > datetime.now(timezone.utc).date():
            raise ValueError("Future resource date")
        meta.update(source_url=url, catalogue_url=URL, file_modified=str(modified))
        body, _, _ = nzfetch.fetch_bytes(url, timeout=16, max_bytes=2000000, allowed_hosts={HOST})
        meta["retrieved_at"] = provenance(URL, OWNER)["retrieved_at"]
        if len(body) != record["size"]:
            raise ValueError("Incomplete or changed download size")
        return parse(workbook(body), args, datetime.now(ZoneInfo(ZONE)).strftime("%Y-%m"), meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Sydney time zone data", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError,
            zipfile.BadZipFile, ET.ParseError, RuntimeError) as exc:
        return error_envelope(6, f"Cannot verify TrainLink workbook: {exc}", meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, data["meta"]["source_url"])
        print("{month} Australia/Sydney | latest {latest_data} | file {file_modified} | retrieved {retrieved_at} | "
              "{returned} of {total} service rows\n{warning}".format(**data["meta"]))
        for row in data["results"]:
            print(row["mode"], row["service"], row["description"] or "description unknown",
                  "| trips", row["trip_label"] or "unknown", row["cell"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
