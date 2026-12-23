#!/usr/bin/env python3
"""Read the newest DATA SA South Australian Private Rent Report."""
import argparse
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

CATALOGUE = "https://data.sa.gov.au/data/api/3/action/package_show?id=private-rent-report"
PACKAGE = "8eb97a72-9919-448b-8de6-fc1530b3f7ec"
OWNER = "South Australian Housing Trust"
LICENCE = "CC BY 4.0"
CAUTION = ("Historical bonds, excluding cancelled and unlodged bonds. Counts of 1–5 may be suppressed (*). "
           "Flat and house totals are rounded to the nearest five. Keep Metro and Country separate.")
NETWORK = {"timeout": 12, "allowed_hosts": {"data.sa.gov.au"}}


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def latest(response, today):
    package = response["result"]
    if (response["success"] is not True or package["id"] != PACKAGE
            or len(package["resources"]) != package["num_resources"]):
        raise ValueError("unexpected DATA SA package")
    releases = {}
    for item in package["resources"]:
        match = re.fullmatch(r"Private Rental Report ([0-9]{4})-(03|06|09|12)", item["name"])
        if not match:
            raise ValueError("unrecognised release name")
        key = (int(match[1]), int(match[2]) // 3)
        if key in releases:
            raise ValueError("duplicate quarterly release")
        releases[key] = item
    if not releases:
        raise ValueError("no release listed")
    year, quarter = max(releases)
    end = date(year + (quarter == 4), quarter * 3 % 12 + 1, 1) - timedelta(days=1)
    if not 0 <= (today - end).days <= 365:
        raise ValueError(f"stale or future quarter ending {end}")
    item = releases[year, quarter]
    base = f"https://data.sa.gov.au/data/dataset/{PACKAGE}/resource/{item['id']}/download/"
    if (item["format"] != "XLSX" or item["state"] != "active"
            or not re.fullmatch(r"[a-f0-9-]{36}", item["id"])
            or not re.fullmatch(re.escape(base) + r"[A-Za-z0-9_-]+\.xlsx", item["url"])):
        raise ValueError("unexpected quarterly workbook resource")
    return end, item


def read_rows(body, sheet):
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        if (len(book.namelist()) != len(set(book.namelist())) or
                sum(entry.file_size for entry in book.infolist()) > 6_000_000):
            raise ValueError("oversized or duplicate workbook parts")
        strings = ["".join(el.itertext()).strip() for el in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        root = ET.fromstring(book.read(f"xl/worksheets/sheet{sheet}.xml"))
    rows = {}
    for row in root.findall(".//{*}row"):
        i = int(row.attrib["r"])
        if i in rows:
            raise ValueError("duplicate row")
        rows[i] = {}
        for cell in row.findall("{*}c"):
            raw = cell.findtext("{*}v")
            if cell.find("{*}f") is not None or cell.get("t", "n") not in ("s", "n"):
                raise ValueError("unexpected cell format")
            if raw is None:
                continue
            match = re.fullmatch(r"([A-Z]|AA)" + str(i), cell.attrib["r"])
            if not match or match[1] in rows[i]:
                raise ValueError("unexpected column")
            if cell.get("t") == "s":
                if not raw.isdecimal():
                    raise ValueError("invalid text reference")
                raw = strings[int(raw)]
            rows[i][match[1]] = raw
    return rows


BEDROOMS = ["1 bedroom", "2 bedrooms", "3 bedrooms", "4+ bedrooms"]
TYPES = ["Flats/Units", "Houses", "Other/Unknown"]
PAIRS = list(zip("BDFHJLNPRTVXZ", list("CEGIKMOQSUWY") + ["AA"]))
LABELS = [(kind, beds) for kind in TYPES[:2] for beds in BEDROOMS + ["All"]]
LABELS += [(TYPES[2], "Not applicable"), (TYPES[2], "All"), ("Total", "All")]


def headers(rows, end, kind):
    start = end.replace(month=end.month - 2, day=1)
    title = (f"{kind} by dwelling type and number of bedrooms: Number of bonds lodged and median "
             f"weekly rental, 1 {start:%B} - {end:%d %B %Y}, South Australia")
    groups = dict(zip("BLV", TYPES))
    for label, (a, b) in zip(TYPES + ["Total"], [PAIRS[i] for i in (4, 9, 11, 12)]):
        groups[a], groups[b] = label + " Count", label + " Median"
    columns = {"A": "Row Labels"}
    for i in (0, 1, 2, 3, 5, 6, 7, 8, 10):
        a, b = PAIRS[i]
        columns[a], columns[b] = "Count", "Median"
    if (rows[14]["A"] != title or rows[15] != groups or rows[17] != columns
            or rows[16] != dict(zip("BDFHLNPRV", BEDROOMS * 2 + ["Not applicable"]))
            or 'Excludes bonds that have been "cancelled" or "unlodged"' not in rows[8]["A"]
            or '1 to 5 dwellings the number is replaced with a "*"' not in rows[9]["A"]
            or "Flat/House totals have been rounded to the nearest 5" not in rows[10]["A"]):
        raise ValueError("unexpected period, units, columns or suppression notes")


def measures(row):
    values = []
    for (a, b), (dwelling, bedrooms) in zip(PAIRS, LABELS):
        count, rent = row.get(a), row.get(b)
        if count is None and rent is None and a != "Z":
            values.append(dict(dwelling=dwelling, bedrooms=bedrooms, bonds=None, median_aud_per_week=None))
            continue
        if not (count == "*" or re.fullmatch(r"[1-9]\d*", count or "")):
            raise ValueError("invalid or missing count")
        if not re.fullmatch(r"\d+(?:\.\d+)?", rent or "") or not 0 < float(rent) < float("inf"):
            raise ValueError("invalid or missing weekly rent")
        values.append(dict(dwelling=dwelling, bedrooms=bedrooms, bonds="*" if count == "*" else int(count),
                           median_aud_per_week=float(rent)))
    return values


def parse(body, end, place):
    postcode = place.isdecimal()
    rows = read_rows(body, 2 if postcode else 1)
    headers(rows, end, "Postcode" if postcode else "Suburbs")
    seen, results = set(), []
    i = 18
    for area in ("Metro", "Country"):
        if rows[i] != {"A": area}:
            raise ValueError("missing area heading")
        i += 1
        first = i
        while rows[i]["A"] != area + " Total":
            row = rows[i]
            name = row["A"]
            key = (area, name.casefold())
            if not name or key in seen or name.isdecimal() != postcode or name.endswith(" Total"):
                raise ValueError("invalid or duplicate locality")
            seen.add(key)
            data = measures(row)
            if name.casefold() == place:
                results.append(dict(area=area, **{"postcode" if postcode else "suburb": name}, figures=data))
            i += 1
        if first == i:
            raise ValueError("empty area")
        measures(rows[i])
        i += 1
    if i != max(rows) or rows[i]["A"] != "Grand Total":
        raise ValueError("missing final total or unexpected rows")
    measures(rows[i])
    if not results:
        raise InvalidInput("no exact suburb or postcode in the published quarter")
    return results, len(seen)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("place", help="exact suburb or four-digit postcode")
    parser.add_argument("--json", action="store_true", help="JSON is the default")
    meta = provenance(CATALOGUE, OWNER, licence=LICENCE)
    try:
        place = parser.parse_args(argv).place.strip().casefold()
        if not place or (place.isdecimal() and not re.fullmatch("5[0-9]{3}", place)):
            raise InvalidInput("provide a suburb or South Australian postcode")
        package = nzfetch.fetch_json(CATALOGUE, max_bytes=500_000, **NETWORK)
        today = datetime.now(ZoneInfo("Australia/Adelaide")).date()
        end, item = latest(package, today)
        url = item["url"]
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=end.isoformat())
        body, _, final = nzfetch.fetch_bytes(url, max_bytes=1_000_000, **NETWORK)
        if final != url or len(body) != item["size"]:
            raise ValueError("download URL or size differs from catalogue")
        results, total = parse(body, end, place)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Adelaide time zone required", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify DATA SA private rents: {exc}", meta)
    stale = (today - end).days > 135
    meta.update(total=total, returned=len(results), complete=True, catalogue_url=CATALOGUE,
                period=item["name"], stale=stale, caution=("Stale quarter. " if stale else "") + CAUTION)
    return result_envelope(results, meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
