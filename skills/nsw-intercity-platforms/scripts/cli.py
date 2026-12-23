#!/usr/bin/env python3
"""Read NSW Intercity platform alignment and carriage count records."""
import argparse
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Transport for NSW"
HOST = "opendata.transport.nsw.gov.au"
URL = "https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=intercity-trains-short-platforms"
BASE = (f"https://{HOST}/data/dataset/f6c03a42-1aaa-49a4-9057-c8ef2db7a554/"
        "resource/00d8b498-899f-4489-b264-53bc9f3f1ce6/download/")
HEADER = ("PlatformTSN PlatformNode PlatformName SetTypeCode SetTypeName MaxCarsInConsist "
          "PlatformAlignmentCode PlatformAlignmentDesc MaxCarsOnPlatform CarsOffPlatform").split()
ALIGNMENT = {"F": "Front", "R": "Rear", "M": "Middle"}
NOTE = ("Static workbook. Current applicability unknown. This does not identify a service's train, "
        "platform or available doors. Do not infer carriage positions or boarding instructions.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def download(meta):
    data = nzfetch.fetch_json(URL, timeout=12, max_bytes=300_000, allowed_hosts={HOST})
    if data["success"] is not True or data["result"]["name"] != "intercity-trains-short-platforms":
        raise ValueError("Unexpected catalogue")
    entry, = [r for r in data["result"]["resources"] if r["format"] == "XLSX"]
    match = re.fullmatch(re.escape(BASE) + r"intercity-train-platforms_([0-9]{8})\.xlsx", entry["url"])
    if not match or entry["name"] != "Intercity Train Platforms" or type(entry["size"]) is not int:
        raise ValueError("Unexpected Intercity workbook")
    stamp = datetime.strptime(match[1], "%Y%m%d").date()
    if stamp > datetime.now(ZoneInfo("Australia/Sydney")).date():
        raise ValueError("Future workbook date")
    meta.update(latest_data=stamp.isoformat(), source_url=entry["url"], catalogue_url=URL,
                date_basis="Date in workbook filename. Effective date unspecified.")
    raw, _, _ = nzfetch.fetch_bytes(entry["url"], timeout=15, max_bytes=1_000_000, allowed_hosts={HOST})
    if len(raw) != entry["size"]:
        raise ValueError("Workbook size differs from catalogue")
    return raw


def table(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as book:
        names = book.namelist()
        if len(set(names)) != len(names) or sum(e.file_size for e in book.infolist()) > 15_000_000:
            raise ValueError("Duplicate or oversized workbook parts")
        workbook = ET.fromstring(book.read("xl/workbook.xml"))
        sheet, = workbook.findall(".//{*}sheet")
        if sheet.get("state", "visible") != "visible" or sum(n.startswith("xl/worksheets/sheet") for n in names) != 1:
            raise ValueError("Expected one visible worksheet")
        strings = ["".join(t.text or "" for t in s.findall("./{*}t"))
                   for s in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        grid = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    rows = grid.findall("./{*}sheetData/{*}row")
    size = grid.find("{*}dimension")
    if len(rows) < 2 or size is None or size.get("ref") != f"A1:J{len(rows)}":
        raise ValueError("Incomplete worksheet")
    if grid.find(".//{*}f") is not None or grid.find(".//{*}mergeCell") is not None:
        raise ValueError("Unexpected formulas or merged cells")
    for number, row in enumerate(rows, 1):
        if row.get("r") != str(number) or len(row) != 10 or row.get("hidden", "0") != "0":
            raise ValueError("Incomplete or hidden row")
        values = []
        for column, cell in zip("ABCDEFGHIJ", row):
            value = cell.findtext("{*}v")
            if cell.get("r") != column + str(number) or not value or cell.get("t", "n") not in ("n", "s"):
                raise ValueError("Missing or unexpected cell")
            if cell.get("t") == "s":
                if not value.isdigit() or int(value) >= len(strings):
                    raise ValueError("Invalid shared string")
                value = strings[int(value)]
            if not value.strip():
                raise ValueError("Blank cell")
            values.append(value)
        if number == 1:
            if values != HEADER:
                raise ValueError("Changed platform columns")
        else:
            yield values


def select(raw, args, meta):
    seen = set()
    rows = []
    for tsn, node, name, code, train, length, alignment, label, on, off in table(raw):
        station, _, platform = name.rpartition(", Platform ")
        if (not station or not all(v.isdigit() for v in (platform, tsn, length, on, off))
                or ALIGNMENT.get(alignment) != label):
            raise ValueError("Unexpected platform or alignment")
        length, on, off = int(length), int(on), int(off)
        key = (tsn, code, length)
        if key in seen or on < 1 or on + off != length:
            raise ValueError("Duplicate record or inconsistent car counts")
        seen.add(key)
        if args.station.strip().casefold() not in (station.casefold(), station.removesuffix(" Station").casefold()):
            continue
        if args.platform is not None and platform != args.platform:
            continue
        if args.set_type is not None and code != args.set_type:
            continue
        if args.cars is not None and length != args.cars:
            continue
        rows.append(dict(platform_tsn=tsn, platform_node=node, platform_name=name, set_type_code=code,
                         set_type_name=train, max_cars_in_consist=length, platform_alignment_code=alignment,
                         platform_alignment=label, max_cars_on_platform=on, cars_off_platform=off))
    if not rows:
        raise InputError("No matching record. Check the station name or omit optional filters.")
    meta.update(total=len(seen), returned=len(rows), paging_complete=True, unit="cars (carriages)", note=NOTE)
    return result_envelope(rows, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("station", help="exact station name, final Station optional")
    parser.add_argument("--platform", help="published platform number")
    parser.add_argument("--set-type", type=str.upper, help="published set type code")
    parser.add_argument("--cars", type=int, help="match MaxCarsInConsist")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if not args.station.strip():
            raise InputError("Provide the station name")
        raw = download(meta)
        meta["retrieved_at"] = provenance(URL, OWNER)["retrieved_at"]
        return select(raw, args, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Sydney time zone data", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, ET.ParseError, zipfile.BadZipFile, zlib.error, RuntimeError, EOFError) as exc:
        return error_envelope(6, f"Cannot verify platform data: {exc}", meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | workbook {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['source_url']} | {meta['returned']} of {meta['total']} rows")
        print(NOTE)
        for row in data["results"]:
            print("{platform_name} | {set_type_code} {set_type_name} | {max_cars_in_consist} cars | "
                  "{platform_alignment} | max {max_cars_on_platform} on | {cars_off_platform} off".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
