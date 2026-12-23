#!/usr/bin/env python3
"""Read the newest DATA SA metropolitan Adelaide house sales workbook."""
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

CATALOGUE = "https://data.sa.gov.au/data/api/3/action/package_show?id=metro-median-house-sales"
PACKAGE = "0d447195-1158-4a3c-8cc7-0e333b87eb72"
OWNER = "Department for Housing and Urban Development, South Australia"
LICENCE = "CC BY 4.0"
CAUTION = ("Small sales counts and changes in the mix of houses sold can affect medians. "
           "Suburbs may repeat under multiple cities. Do not sum those counts.")
NETWORK = {"timeout": 12, "allowed_hosts": {"data.sa.gov.au"}}


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def latest(response, today):
    package = response["result"]
    if response["success"] is not True or package["id"] != PACKAGE:
        raise ValueError("unexpected DATA SA package")
    releases = {}
    for item in package["resources"]:
        match = re.fullmatch(r"Metropolitan Median House Sales Q([1-4]) ([0-9]{4})", item["name"])
        if not match:
            raise ValueError("unrecognised release name")
        key = (int(match[2]), int(match[1]))
        if key in releases:
            raise ValueError("duplicate quarterly release")
        releases[key] = item
    if not releases:
        raise ValueError("no release listed")
    year, quarter = max(releases)
    end = date(year + (quarter == 4), quarter * 3 % 12 + 1, 1) - timedelta(days=1)
    if not 0 <= (today - end).days <= 135:
        raise ValueError(f"stale or future quarter ending {end}")
    item = releases[year, quarter]
    base = f"https://data.sa.gov.au/data/dataset/{PACKAGE}/resource/{item['id']}/download/"
    if (item["format"] != "XLSX" or item["state"] != "active"
            or not re.fullmatch(r"[a-f0-9-]{36}", item["id"])
            or not re.fullmatch(re.escape(base) + r"[A-Za-z0-9_-]+\.xlsx", item["url"])):
        raise ValueError("unexpected quarterly workbook resource")
    return year, quarter, item


def read_rows(body):
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        if (len(book.namelist()) != len(set(book.namelist())) or
                sum(entry.file_size for entry in book.infolist()) > 5_000_000):
            raise ValueError("oversized or duplicate workbook parts")
        strings = ["".join(el.itertext()).strip() for el in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        sheet = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    for row in sheet.findall(".//{*}row"):
        cells = row.findall("{*}c")
        if [c.attrib["r"] for c in cells] != [col + row.attrib["r"] for col in "ABCDEFG"]:
            raise ValueError("missing or reordered workbook cells")
        values = []
        for cell in cells:
            kind, raw = cell.get("t", "n"), cell.findtext("{*}v")
            if raw is None or cell.find("{*}f") is not None or kind not in ("s", "n"):
                raise ValueError("missing or changed sales cell")
            if kind == "s":
                if not raw.isdecimal():
                    raise ValueError("invalid text reference")
                raw = strings[int(raw)]
            values.append(raw)
        yield values


def stats(period, sales, price):
    if not sales and not price:
        return dict(quarter=period, sales=None, median_aud=None)
    if not sales.isdecimal() or not price.isdecimal() or min(int(sales), int(price)) <= 0:
        raise ValueError("incomplete or invalid sales and median pair")
    return dict(quarter=period, sales=int(sales), median_aud=int(price))


def parse(body, year, quarter, suburb):
    rows = read_rows(body)
    prior, now = (f"{quarter}Q {y}" for y in (year - 1, year))
    expected = ["City", "Suburb", f"Sales {prior}", f"Median {prior}",
                f"Sales {now}", f"Median {now}", "Median Change"]
    if next(rows, None) != expected:
        raise ValueError("workbook headers disagree with catalogue quarter")
    seen, matches = set(), []
    published = False
    for city, name, old_n, old_price, count, price, _ in rows:
        key = (city.casefold(), name.casefold())
        if not city or not name or key in seen:
            raise ValueError("missing or duplicate city and suburb")
        seen.add(key)
        current = stats(f"{year}-Q{quarter}", count, price)
        previous = stats(f"{year - 1}-Q{quarter}", old_n, old_price)
        published |= current["sales"] is not None
        if name.casefold() == suburb:
            matches.append(dict(city=city, suburb=name, current=current, prior_year=previous))
    if not published:
        raise ValueError("no current sales published in workbook")
    if not matches:
        raise InvalidInput(f"No exact suburb match in metropolitan Adelaide for {now}")
    return matches


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("suburb", help="exact suburb, case insensitive")
    parser.add_argument("--json", action="store_true")
    meta = provenance(CATALOGUE, OWNER, licence=LICENCE)
    try:
        suburb = parser.parse_args(argv).suburb.strip().casefold()
        if not suburb:
            raise InvalidInput("supply a suburb")
        package = nzfetch.fetch_json(CATALOGUE, max_bytes=500_000, **NETWORK)
        year, quarter, item = latest(package, datetime.now(ZoneInfo("Australia/Adelaide")).date())
        url = item["url"]
        meta = provenance(url, OWNER, licence=LICENCE)
        body, _, final = nzfetch.fetch_bytes(url, max_bytes=500_000, **NETWORK)
        if final != url or len(body) != item["size"]:
            raise ValueError("download URL or size differs from catalogue")
        results = parse(body, year, quarter, suburb)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Adelaide time zone required", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify DATA SA house sales: {exc}", meta)
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=f"{year}-Q{quarter}")
    meta.update(total=len(results), complete=True, catalogue_url=CATALOGUE, caution=CAUTION)
    return result_envelope(results, meta)


def main(argv):
    data = lookup(argv)
    error = data.get("error", {})
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"Metropolitan Adelaide house sales · all {meta['total']} matching rows")
        for r in data["results"]:
            print(f"{r['suburb']} · City {r['city']}")
            for period in (r["current"], r["prior_year"]):
                figures = (f"{period['sales']} sales · median AUD {period['median_aud']:,}"
                           if period["sales"] is not None else "sales and median unknown")
                print(f"  {period['quarter']}  {figures}")
        print(CAUTION, meta["source_url"], f"{OWNER} · {LICENCE} · retrieved {meta['retrieved_at']}", sep="\n")
    return error.get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
