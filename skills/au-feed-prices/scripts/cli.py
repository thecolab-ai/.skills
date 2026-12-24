#!/usr/bin/env python3
"""Read the latest weekly dairy feed price ranges by region and variety."""
import html
import unicodedata
import argparse
from datetime import date, datetime, timedelta
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from zoneinfo import ZoneInfo
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://www.dairyaustralia.com.au/industry-reports/hay-and-grain-reports"
OWNER = "Dairy Australia"
HOSTS = {"www.dairyaustralia.com.au", "assets.dairyaustralia.com.au"}
LICENCE = "Copyright Dairy Australia Limited"
EPOCH = date(1899, 12, 30)
COUNTS = {"hay": 45, "grain": 49}
NOTES = {
    "hay": "AFIA. Indicative mid-range shedded hay, good quality and colour, without weather damage.",
    "grain": "Bendigo Bank Agribusiness. Regional stockfeed wheat grades and F1 barley. "
             "Use WEEKLY DATA variety labels. Summary headings can differ for Central Districts SA."
}
BASIS = ("Delivered to dairy farms including allowances for freight, storage and marketing. "
         "Estimates vary with quality. Null prices are unavailable, never zero.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def edition(page, kind):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete report listing")
    name = kind.title()
    dates = []
    for label in ("Historical Data", "Weekly Insights"):
        stamp, = re.findall(rf">{name} Report - {label} - (\d{{1,2}} [A-Za-z]+ \d{{4}})<", page)
        dates.append(datetime.strptime(stamp, "%d %B %Y").date())
    if dates[0] != dates[1]:
        raise ValueError("Weekly report and workbook dates disagree")
    url, = re.findall(r'href="(https://assets\.dairyaustralia\.com\.au/api/public/content/'
                      + name + r'-Report-Historical-Data-[^"]+)"', page)
    if not re.fullmatch(r".*/" + name + "-Report-Historical-Data-" + stamp.replace(" ", "-")
                        + r"(?:\?v=[0-9a-f]+)?", url):
        raise ValueError("Unexpected report link")
    return dates[0], url


def part(book, path):
    if book.namelist().count(path) != 1 or book.getinfo(path).file_size > 12_000_000:
        raise ValueError("Missing or oversized XLSX part")
    raw = book.read(path)
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ValueError("Unexpected XML declarations")
    return raw


def column(ref):
    n = 0
    for ch in ref:
        n = n * 26 + ord(ch) - 64
    return n


def cells(row, strings):
    out = {}
    for c in row.findall("{*}c"):
        coord = re.fullmatch(r"([A-Z]+)(\d+)", c.get("r", ""))
        if not coord or coord[2] != row.get("r"):
            raise ValueError("Invalid cell")
        col = column(coord[1])
        value = c.findtext("{*}v")
        if col in out or c.get("t", "n") not in ("n", "s"):
            raise ValueError("Duplicate or unexpected cell")
        if value is not None:
            if c.get("t") == "s":
                if not value.isdecimal():
                    raise ValueError("Bad string index")
                value = strings[int(value)]
            out[col] = value
    return out


def unpack(raw, day, kind):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        book = ET.fromstring(part(archive, "xl/workbook.xml"))
        sheets = [s.get("name") for s in book.findall(".//{*}sheet")]
        if sheets[:3] != ["CONTENTS", "WEEKLY SUMMARY", "WEEKLY DATA"] or any(
                n.get("date1904", "0") not in ("0", "false") for n in book.findall("{*}workbookPr")):
            raise ValueError("Workbook changed")
        strings = ["".join(s.itertext()).strip() for s in ET.fromstring(part(archive, "xl/sharedStrings.xml"))]
        summary = ET.fromstring(part(archive, "xl/worksheets/sheet2.xml"))
        terms = ("AFIA", "shedded hay", "without weather damage", "mid-range product") if kind == "hay" else (
            "Bendigo Bank Agribusiness", "stockfeed", "F1 for barley")
        notes = [strings[int(c.findtext("{*}v"))] for c in summary.findall(".//{*}c")
                 if c.get("t") == "s" and c.get("r", "").startswith("A")]
        if not any(all(term in note for term in (*terms, "delivery to dairy farm", "exclusive of GST"))
                   for note in notes):
            raise ValueError("Changed price basis")
        serial = str((day - EPOCH).days)
        if summary.findtext(".//{*}c[@r='B7']/{*}v") != serial:
            raise ValueError("Summary date does not match listing")
        data = part(archive, "xl/worksheets/sheet3.xml")
    rows = {}
    for _, row in ET.iterparse(io.BytesIO(data)):
        if not row.tag.endswith("}row"):
            continue
        key = int(row.attrib["r"])
        if key in (4, 7, 8, 9, 10) or (key > 10 and row.findtext(f"{{*}}c[@r='C{key}']/{{*}}v") == serial):
            key = key if key <= 10 else "prices"
            if key in rows:
                raise ValueError("Duplicate header or reporting date")
            rows[key] = cells(row, strings)
        row.clear()
    if rows[4][4] != "historical weekly price ranges and midpoints, by region and variety ($/tonne)":
        raise ValueError("Price units changed")
    return rows


def parse(rows, kind):
    if [rows[i][3] for i in (7, 8, 9)] != ["State", "Region", "Variety"]:
        raise ValueError("Expected regional variety columns")
    columns = range(4, 4 + COUNTS[kind] * 4, 4)
    if any(set(rows[i]) != {3, *columns} for i in (7, 8, 9)):
        raise ValueError("Unexpected variety count")
    result = []
    seen = set()
    for col in columns:
        if [rows[10][col+i] for i in range(4)] != ["Min", "Max", "Midpoint", "$ Change"]:
            raise ValueError("Changed price columns")
        state, region, variety = [rows[i][col] for i in (7, 8, 9)]
        identity = (region.casefold(), variety.casefold())
        if identity in seen or not all((state, region, variety)):
            raise ValueError("Duplicate or missing regional variety")
        seen.add(identity)
        prices = [rows["prices"].get(col+i) for i in range(3)]
        if prices in ([None]*3, ["N/A"]*3):
            low = high = None
        else:
            low, high, mid = map(float, prices)
            if not (0 < low <= high < 1_000_000 and abs((low+high)/2 - mid) < 0.001):
                raise ValueError("Invalid range or midpoint")
        result.append(dict(state=state, region=region, variety=variety, min_aud_t=low, max_aud_t=high))
    if len({r["region"] for r in result}) != 12 or all(r["min_aud_t"] is None for r in result):
        raise ValueError("Incomplete weekly data")
    return result


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=COUNTS)
    parser.add_argument("--region", help="part of a dairy region name")
    parser.add_argument("--variety", help="part of a feed name")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        filters = {k: plain(v) for k, v in vars(args).items() if k in ("region", "variety") and v is not None}
        if not all(filters.values()):
            raise Invalid("Enter nonblank filters")
        page = nzfetch.fetch_text(url, allowed_hosts=HOSTS, timeout=15, max_bytes=1_000_000, same_page=True)
        day, url = edition(page, args.kind)
        age = (datetime.now(ZoneInfo("Australia/Melbourne")).date() - day).days
        if age < 0:
            raise ValueError("Future report date")
        body, _, _ = nzfetch.fetch_bytes(url, allowed_hosts=HOSTS, timeout=25, max_bytes=5_000_000, same_page=True)
        rows = parse(unpack(body, day, args.kind), args.kind)
        matches = [r for r in rows if all(v in plain(r[k]) for k, v in filters.items())]
        if not matches:
            raise Invalid("No matching regional variety. Omit filters to list reported series.")
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=day.isoformat())
        meta.update(report_url=URL, kind=args.kind, total=len(rows), returned=len(matches), paging_complete=True,
                    partial=any(r["min_aud_t"] is None for r in matches), stale=age > 21,
                    basis=BASIS + " " + NOTES[args.kind], units="AUD per tonne excluding GST")
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, ET.ParseError, RuntimeError,
            zipfile.BadZipFile, zlib.error, EOFError, OverflowError):
        return error_envelope(6, "Cannot verify report date, layout or prices", provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(f"{OWNER} | {m['kind']} {m['latest_data']} | {m['returned']}/{m['total']} | {m['units']}")
        print(m["source_url"], "retrieved", m["retrieved_at"])
        print(m["basis"])
        if m["stale"]:
            print("Stale edition. Current prices unknown.")
        for row in data["results"]:
            prices = "unknown" if row["min_aud_t"] is None else f"{row['min_aud_t']:g}–{row['max_aud_t']:g}"
            print(row["state"], row["region"], row["variety"], prices, sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
