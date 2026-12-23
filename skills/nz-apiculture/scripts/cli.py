#!/usr/bin/env python3
"""Read the latest annual MPI apiculture monitoring workbook."""
import argparse
from datetime import date, datetime
from html import unescape
import io
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urljoin
import xml.etree.ElementTree as ET
import zipfile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Ministry for Primary Industries"
HOSTS = {"www.mpi.govt.nz"}
INDEX = "https://www.mpi.govt.nz/resources-and-forms/economic-intelligence/farm-monitoring"
ZONE = "Pacific/Auckland"
TABLES = {
    "registrations": (5, "Table 3: New Zealand beekeeping enterprise, apiary and hive statistics",
                      "Registered counts at 30 June. Hives are live colonies. Apiaries and hives by wintering site. "
                      "Table 3 totals can differ from other tables due to mapping. Source NZ Bee Health and Biosecurity."),
    "crop": (4, "Table 2: New Zealand honey crop estimates",
             "Year ended 30 June. Estimated tonnes and kg per hive including non-producing hives. "
             "Source AsureQuality, MPI and New Zealand Bee Health and Biosecurity."),
    "prices": (7, "Table 5: Prices/returns for bee products",
               "Year ended 30 June. Bulk honey prices paid to beekeepers, NZD/kg excluding GST. "
               "Beekeepers provide packaging and generally cover freight. Mānuka is supplier-identified "
               "and prices vary by grading and specifications. Historical ranges from AsureQuality and MPI."),
}
REGIONS = ("Northland", "Auckland", "Waikato", "Bay of Plenty", "Gisborne", "Taranaki", "Manawatu-Wanganui",
           "Hawke's Bay", "Greater Wellington", "North Island total", "Nelson-Tasman", "Marlborough",
           "Canterbury", "West Coast", "Otago", "Southland", "South Island total", "New Zealand total")


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fold(text):
    plain = unicodedata.normalize("NFD", text.casefold().replace("’", "'"))
    return "".join(c for c in plain if not unicodedata.combining(c)).strip()


def latest(page, today):
    if not page.strip().endswith("</html>") or re.search(r"""rel=['"]next['"]""", page):
        raise ValueError("Incomplete or paged monitoring index")
    links = re.findall(r"<a\b([^>]*)>(.*?)</a>", page, re.S)
    for attrs, body in links:
        text = " ".join(unescape(re.sub("<[^>]+>", "", body)).split())
        if not re.search("apiculture monitoring", text, re.I):
            continue
        title = re.fullmatch(r"(20\d\d) Apiculture monitoring data \[XLSX, [^\]]+\]", text, re.I)
        path = re.search(r'href="(/dmsdocument/\d+-[A-Za-z0-9-]+)"', attrs)
        size = re.search(r'data-size="([0-9]+)"', attrs)
        if not title or not path or not size or "-" + title[1] + "-" not in path[1]:
            raise ValueError("New or unrecognised apiculture link")
        years = re.findall(r"(20\d\d) (?:MPI )?Apiculture monitoring", unescape(page), re.I)
        if not years or max(years) != title[1]:
            raise ValueError("Newer apiculture publication listed")
        end = date(int(title[1]), 6, 30)
        if not 0 <= (today - end).days <= 620:
            raise ValueError("Stale or future monitoring year")
        return urljoin(INDEX, path[1]), end, int(size[1])
    raise ValueError("No monitoring workbook")


def worksheet(blob, number):
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        def xml(path):
            if archive.namelist().count(path) != 1 or archive.getinfo(path).file_size > 1_000_000:
                raise ValueError("Unexpected workbook part")
            return ET.fromstring(archive.read(path))

        strings = ["".join(t.text or "" for t in s.findall(".//{*}t")).strip()
                   for s in xml("xl/sharedStrings.xml")]
        sheet = xml(f"xl/worksheets/sheet{number}.xml")
        cells = {}
        for cell in sheet.findall(".//{*}c"):
            raw = cell.findtext("{*}v")
            if raw is None:
                continue
            key, kind = cell.attrib["r"], cell.get("t", "n")
            if key in cells or kind not in ("s", "n") or (kind == "s" and not raw.isdigit()):
                raise ValueError("Duplicate or unexpected cell")
            cells[key] = strings[int(raw)] if kind == "s" else raw
        return cells


def expect(cells, expected):
    for key, value in expected.items():
        if cells[key] != value:
            raise ValueError(f"Changed table label or period at {key}")


def count(value):
    if not re.fullmatch("[0-9]+", value):
        raise ValueError("Missing or invalid count")
    return int(value)


def registrations(cells, year):
    expect(cells, {"C4": "Beekeeping enterprises2", "H4": "Apiaries2", "M4": "Hives2",
                   "B5": "AS AT 30 JUNE3", "G5": year, "L5": year, "Q5": year, "B6": "REGION"})
    if "R5" in cells or "wintering sites" not in cells["B30"] or "live bee colonies" not in cells["B29"]:
        raise ValueError("Registration table or definitions changed")
    rows = []
    for i, name in zip([*range(7, 17), *range(18, 25), 26], REGIONS):
        expect(cells, {f"B{i}": name})
        rows.append(dict(region=name, enterprises=count(cells[f"G{i}"]), apiaries=count(cells[f"L{i}"]),
                         hives=count(cells[f"Q{i}"])))
    for column in ("enterprises", "apiaries", "hives"):
        for subset, total in [(rows[:9], rows[9]), (rows[10:16], rows[16]), ([rows[9], rows[16]], rows[17])]:
            if sum(r[column] for r in subset) != total[column]:
                raise ValueError("Regional registrations disagree with published totals")
    return rows


def crop(cells, year):
    expect(cells, {"B4": "YEAR ENDED 30 JUNE", "N4": f"{year} (tonnes)"})
    rows = []
    for name, i, j in [("North Island", 5, 6), ("South Island", 8, 9), ("New Zealand", 11, 13)]:
        expect(cells, {f"B{i}": name + " total", f"B{j}": name + " yield/hive (kg)"})
        value = cells[f"N{j}"]
        if not re.fullmatch(r"\d{1,4}(?:\.\d+)?", value):
            raise ValueError("Unknown yield")
        rows.append(dict(area=name, estimated_tonnes=count(cells[f"N{i}"]), kg_per_hive=round(float(value), 1)))
    if rows[0]["estimated_tonnes"] + rows[1]["estimated_tonnes"] != rows[2]["estimated_tonnes"]:
        raise ValueError("Inconsistent estimated tonnage")
    return rows


def prices(cells, year):
    expect(cells, {"B4": "YEAR ENDED 30 JUNE", "O4": f"{int(year)-1}/{year[-2:]}",
                   "B5": "Bulk honey1 ($ per kg)", "B10": "Beeswax3 ($ per kg)",
                   "B25": "All prices are exclusive of GST."})
    if "Prices paid to beekeepers" not in cells["B26"] or "identified by the beekeeper" not in cells["B27"]:
        raise ValueError("Changed price notes")
    rows = []
    for i, name in enumerate(("Light (clover type)", "Light amber", "Dark, including honeydew", "Mānuka"), 6):
        expect(cells, {f"C{i}": name + ("2" if i == 9 else "")})
        amount = cells[f"O{i}"]
        match = re.fullmatch(r"(\d{1,4}\.\d\d)-(\d{1,4}\.\d\d)", amount)
        if not match or not 0 < float(match[1]) <= float(match[2]):
            raise ValueError("Missing or invalid bulk honey range")
        rows.append(dict(honey=name, range_nzd_per_kg_ex_gst=amount))
    return rows


def read(argv):
    meta = provenance(INDEX, OWNER)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("command", choices=TABLES)
        parser.add_argument("--region", help="exact region or total label for registrations")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        if args.region is not None and (args.command != "registrations"
                                        or fold(args.region) not in map(fold, REGIONS)):
            raise InputError("Use --region for registrations only. Choose " + ", ".join(REGIONS))
        page = nzfetch.fetch_text(INDEX, timeout=35, max_bytes=1_000_000, allowed_hosts=HOSTS)
        url, end, size = latest(page, datetime.now(ZoneInfo(ZONE)).date())
        blob, _, _ = nzfetch.fetch_bytes(url, timeout=35, max_bytes=1_000_000, allowed_hosts=HOSTS)
        if len(blob) != size:
            raise ValueError("Workbook size disagrees with index")
        number, title, note = TABLES[args.command]
        cells = worksheet(blob, number)
        year = str(end.year)
        if not cells["B2"].startswith(title) or not cells["B2"].endswith(" to " + year):
            raise ValueError("Monitoring table or year changed")
        rows = {"registrations": registrations, "prices": prices, "crop": crop}[args.command](cells, year)
        meta.update(source_url=url, listing_url=INDEX, latest_data=end.isoformat(), table=cells["B2"],
                    note=note, time_zone=ZONE, total=len(rows), paging_complete=True)
        if args.region:
            rows = [r for r in rows if fold(r["region"]) == fold(args.region)]
        meta["returned"] = len(rows)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing New Zealand time zone data", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, IndexError, ET.ParseError, zipfile.BadZipFile, zlib.error, RuntimeError,
            OverflowError, EOFError) as exc:
        return error_envelope(6, f"Invalid apiculture report: {exc}", meta)


def main(argv):
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"MPI | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['table']} | {meta['latest_data']} {ZONE} | {meta['returned']} of {meta['total']}")
        print(meta["note"])
        for row in data["results"]:
            print(" | ".join(f"{key}={value}" for key, value in row.items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
