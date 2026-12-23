#!/usr/bin/env python3
"""Read quarterly ABS transfer medians and counts for houses and attached dwellings."""
import argparse
import io
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.abs.gov.au"
PATH = "/statistics/economy/price-indexes-and-inflation/total-value-dwellings/"
PAGE = "https://" + HOST + PATH + "latest-release"
OWNER = "Australian Bureau of Statistics"
TERMS = "ABS copyright and CoreLogic/state notices apply. Queensland data cannot be used for direct marketing."
AREAS = ("Sydney", "Rest of NSW", "Melbourne", "Rest of Vic.", "Brisbane", "Rest of Qld.",
         "Adelaide", "Rest of SA", "Perth", "Rest of WA", "Hobart", "Rest of Tas.",
         "Darwin", "Rest of NT", "Canberra")
SERIES = {
    "Median Price of Established House Transfers (Unstratified)": "house_median_aud_thousands",
    "Median Price of Attached Dwelling Transfers (Unstratified)": "attached_median_aud_thousands",
    "Number of Established House Transfers": "house_transfers",
    "Number of Attached Dwelling Transfers": "attached_transfers",
}
NOTE = ("Original unstratified transfer medians reflect the mix of properties sold. "
        "Latest quarter preliminary. ABS may revise the last ten quarters.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def release(page, today):
    period, = re.findall(r'Reference period</div><div class="field__item">([^<]+)</div>', page)
    released, = re.findall(r'Released</div><div class="field__item">\s*([\d/]+)</div>', page)
    scheduled = re.findall(r"Next Release (\d{1,2}/\d{2}/\d{4})", page)
    released = datetime.strptime(released, "%d/%m/%Y").date()
    upcoming = min(datetime.strptime(s, "%d/%m/%Y").date() for s in scheduled)
    end = datetime.strptime(period, "%B Quarter %Y").date()
    if (end.month % 3 or end.strftime("%Y-%m") >= released.strftime("%Y-%m")
            or released > today or upcoming <= released or "pager__item--next" in page):
        raise ValueError("Inconsistent release dates or paging")
    tag, = re.findall(r'<a href="[^"]+/643202\.xlsx"[^>]*>', page)
    slug = end.strftime("%b-quarter-%Y").lower()
    path = PATH + slug + "/643202.xlsx"
    if (f'href="{path}"' not in tag or "Table 2. Median price and number of transfers (capital city and rest of state)" not in tag):
        raise ValueError("Missing or unexpected Table 2 workbook")
    return "https://" + HOST + path, dict(
        release_page=PAGE, latest_data=end.strftime("%Y-%m"), released=released.isoformat(),
        next_release=upcoming.isoformat(), release_due=today >= upcoming, scope=NOTE,
        methodology="https://www.abs.gov.au/methodologies/total-value-dwellings-methodology/" + slug)


def sheet(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        def read(name):
            if archive.getinfo(name).file_size > 4_000_000 or archive.namelist().count(name) != 1:
                raise ValueError("Unexpected workbook part")
            return ET.fromstring(archive.read(name))

        strings = ["".join(el.itertext()) for el in read("xl/sharedStrings.xml")]
        xml = read("xl/worksheets/sheet2.xml")
    rows = {}
    for row in xml.findall("{*}sheetData/{*}row"):
        index = int(row.attrib["r"])
        if index in rows:
            raise ValueError("Duplicate worksheet row")
        fields = {}
        for cell in row.findall("{*}c"):
            match = re.fullmatch(r"([A-Z]+)" + str(index), cell.attrib["r"])
            if not match or match[1] in fields:
                raise ValueError("Unexpected cell reference")
            col = match[1]
            value = cell.findtext("{*}v")
            if value is None:
                if cell.get("t", "n") != "n" or len(cell):
                    raise ValueError("Unexpected blank cell")
                continue
            if cell.get("t") == "s" and value.isdigit():
                value = strings[int(value)]
            elif cell.get("t", "n") != "n":
                raise ValueError("Unexpected cell type")
            fields[col] = " ".join(value.split())
        rows[index] = fields
    return rows


def quarter(serial):
    day = date(1899, 12, 30) + timedelta(days=int(serial))
    if day.month % 3 or day.day != 1:
        raise ValueError("Unexpected quarterly date")
    return day.strftime("%Y-%m")


def parse(raw, latest, target):
    rows = sheet(raw)
    if len(rows[1]) != len(SERIES) * len(AREAS) or quarter(rows[max(rows)]["A"]) != latest:
        raise ValueError("Incomplete series or unexpected last quarter")
    selected, = [r for i, r in rows.items() if i >= 11 and quarter(r["A"]) == target]
    if set(selected) != set(rows[1]) | {"A"}:
        raise ValueError("Missing or extra transfer data")
    results = {name: {"area": name, "quarter_ending": target} for name in AREAS}
    for col, label in rows[1].items():
        series, area, tail = [p.strip() for p in label.split(";")]
        key = SERIES[series]
        row = results[area]
        count = key.endswith("_transfers")
        if (tail or key in row or rows[2][col] != ("Number" if count else "$'000")
                or rows[3][col] != "Original" or rows[4][col] != "FLOW" or rows[5][col] != "Quarter"
                or quarter(rows[8][col]) != latest):
            raise ValueError("Duplicate or changed series, unit, period or scope")
        value = selected[col]
        if count:
            if not re.fullmatch(r"[1-9][0-9]*", value):
                raise ValueError("Invalid transfer count")
            row[key] = int(value)
        else:
            amount = float(value)
            if not (0 < amount < 1e9 and math.isclose(amount, round(amount, 1), abs_tol=1e-8, rel_tol=0)):
                raise ValueError("Missing or changed price format")
            row[key] = f"{amount:.1f}"
    return list(results.values())


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--area", help="capital city or Rest of STATE, default all")
    parser.add_argument("--quarter", help="ending month YYYY-MM, default latest")
    parser.add_argument("--json", action="store_true")
    url = PAGE
    try:
        args = parser.parse_args(argv)
        choices = {a.casefold().rstrip("."): a for a in AREAS}
        area = None
        if args.area is not None:
            area = choices.get(args.area.strip().casefold().rstrip("."))
            if not area:
                raise InputError("Choose one of " + ", ".join(AREAS))
        if args.quarter is not None and (not re.fullmatch(r"20[0-9]{2}-(03|06|09|12)", args.quarter)
                                         or args.quarter < "2003-09"):
            raise InputError("Use a quarter ending YYYY-03, 06, 09 or 12 from 2003-09")
        page = nzfetch.fetch_text(PAGE, allowed_hosts={HOST}, timeout=12, max_bytes=2_000_000)
        url, info = release(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        latest = info["latest_data"]
        target = args.quarter or latest
        if target > latest:
            raise InputError(f"Latest published quarter ends {latest}")
        raw, _, _ = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
        rows = parse(raw, latest, target)
        matches = [r for r in rows if area is None or r["area"] == area]
        meta = dict(provenance(url, OWNER, licence=TERMS), **info, preliminary=target == latest,
                    total=len(rows), returned=len(matches), complete_workbook=True)
        return result_envelope(matches, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, KeyError, TypeError, IndexError, ET.ParseError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error, OverflowError) as exc:
        code, message = 6, f"Cannot verify ABS transfers workbook: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("ABS | latest {latest_data} | released {released} | next {next_release} | {returned}/{total} areas".format(**info))
        print(NOTE)
        if info["release_due"]:
            print("Release due. Figures may be stale.")
        for row in data["results"]:
            print("{quarter_ending} | {area} | established houses {house_transfers} at median AUD "
                  "{house_median_aud_thousands} thousand | attached dwellings {attached_transfers} "
                  "at median AUD {attached_median_aud_thousands} thousand".format(**row))
        print("{source_url} | retrieved {retrieved_at}".format(**info))
        print(TERMS, info["methodology"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
