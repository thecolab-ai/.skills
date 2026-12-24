#!/usr/bin/env python3
"""Read crop estimates by financial year from the latest ABS horticulture workbook."""
import argparse
from datetime import datetime
from collections import Counter
import io
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.abs.gov.au"
BASE = "/statistics/industry/agriculture/australian-agriculture-horticulture/"
URL = f"https://{HOST}{BASE}latest-release"
OWNER = "Australian Bureau of Statistics"
LICENCE = "© Commonwealth of Australia. ABS CC BY 4.0 with third-party exclusions."
CREDIT = "Estimates from Horticulture Innovation Australia Limited and Wine Australia Corporation (wine grapes)."
NOTE = ("Financial year estimates. na or null means unavailable. Missing combinations are unknown. "
        "Farm gate values are totals in AUD millions. No unit prices or forecasts.")
REGIONS = {"Australia": "Australia", "NSW": "New South Wales", "VIC": "Victoria",
           "QLD": "Queensland", "SA": "South Australia", "WA": "Western Australia",
           "TAS": "Tasmania", "NT": "Northern Territory", "ACT": "Australian Capital Territory"}
TABLES = ["Table " + str(i) for i in range(2, 7)]


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(text.split())


def latest(page, today):
    if "</html>" not in page or re.search(r"""rel=['"]next""", page, re.I):
        raise ValueError("Incomplete index")
    period, = re.findall(r'Reference period</div><div class="field__item">(20[0-9]{2}-[0-9]{2}) financial year</div>', page)
    stamp, = re.findall(r'Released</div><div class="field__item"> *([0-9/]+)</div>', page)
    released = datetime.strptime(stamp, "%d/%m/%Y").date()
    if released > today or released.isoformat() < f"{int(period[:4])+1}-07-01":
        raise ValueError("Inconsistent release date")
    path, = re.findall(r'<a href="([^"]+)" aria-label="Download - Horticultural crops by Australia, '
                       r'state and territory by year xlsx [^"]+"', page)
    if path != BASE + period + "/AAHDC_Aust_Horticulture_" + period.replace("-", "") + ".xlsx":
        raise ValueError("Unexpected horticulture workbook link")
    return "https://" + HOST + path, period, released


def xml(book, path):
    raw = book.read("xl/" + path)
    if b"<!DOCTYPE" in raw:
        raise ValueError("Unexpected XML declarations")
    # Table 4 contains over a million self-closing formatting-only rows.
    return ET.fromstring(re.sub(rb"<row\b[^<>]*/>", b"", raw))


def cells(book, path, strings):
    rows = {}
    for row in xml(book, path).findall("./{*}sheetData/{*}row"):
        n = int(row.attrib["r"])
        if not 1 <= n <= 10000:
            raise ValueError("Invalid row index")
        if n in rows:
            raise ValueError("Duplicate row")
        values = {}
        for cell in row.findall("{*}c"):
            ref = cell.attrib["r"]
            col = ref[0]
            if ref != col + str(n) or col in values:
                raise ValueError("Invalid column reference")
            raw = cell.findtext("{*}v")
            if raw is None:
                continue
            kind = cell.get("t", "n")
            if kind == "s" and raw.isdigit() and int(raw) < len(strings):
                value = strings[int(raw)]
                if not value:
                    continue
            elif kind == "n":
                try:
                    value = float(raw)
                    if not math.isfinite(value):
                        value = None
                except ValueError:
                    value = None
            else:
                value = None
            values[col] = value
        if values:
            rows[n] = values
    return rows


def workbook(payload, period, released):
    with zipfile.ZipFile(io.BytesIO(payload)) as book:
        if (len(book.namelist()) != len(set(book.namelist())) or
                sum(f.file_size for f in book.infolist()) > 65_000_000):
            raise ValueError("Ambiguous or oversized workbook")
        strings = [clean("".join(t.text or "" for t in s.iterfind(".//{*}t")))
                   for s in xml(book, "sharedStrings.xml")]
        rels = {r.attrib["Id"]: r.attrib["Target"] for r in xml(book, "_rels/workbook.xml.rels")}
        sheets = {}
        for sheet in xml(book, "workbook.xml").findall("./{*}sheets/{*}sheet"):
            rid, = [v for k, v in sheet.items() if k.endswith("}id")]
            name = clean(sheet.attrib["name"])
            path = rels[rid]
            if name in sheets or not re.fullmatch(r"worksheets/sheet[0-9]+\.xml", path):
                raise ValueError("Unexpected sheet reference")
            if sheet.get("state", "visible") == "visible":
                sheets[name] = path
        index = cells(book, sheets["Contents"], strings)
        title = "Australian Agriculture: Horticulture, " + period
        release = index[4]["A"].split("(Canberra time) ")
        if (index[3]["A"] != title or len(release) != 2 or
                datetime.strptime(release[1], "%d %B %Y").date() != released):
            raise ValueError("Workbook and release differ")
        if sorted(s for s in sheets if s.startswith("Table ")) != ["Table 1", *TABLES]:
            raise ValueError("Unexpected table list")
        years = [f"{i}-{(i+1)%100:02d}" for i in range(int(period[:4])-4, int(period[:4])+1)]
        rows, skipped = [], []
        for name in TABLES:
            table = cells(book, sheets[name], strings)
            if table[3]["A"] != title or not table[2]["A"].startswith(name + ": "):
                raise ValueError("Wrong table or reference period")
            if years[-1] != period or table[5] != dict(zip("ABCDEFGH", ["Region codes", "Region", "Data item", *years])):
                raise ValueError("Changed financial year headers")
            end = max(table)
            if not table[1]["A"].endswith("A1 to H" + str(end)):
                raise ValueError("Inconsistent table extent")
            footer = ["($m) Millions of dollars", "© Commonwealth of Australia"]
            if name != "Table 5":
                footer.insert(0, "(t) Tonnes")
            if name in ("Table 5", "Table 6"):
                footer.insert(0, "na - not available")
            gap = end - len(footer)
            if gap <= 6 or gap in table or any(table[i] != {"A": v} for i, v in enumerate(footer, gap+1)):
                raise ValueError("Missing or changed units or footer")
            for n in range(6, gap):
                row = table.get(n, {})
                try:
                    rows.append(record(name, n, row, years))
                except ValueError:
                    skipped.append(dict(sheet=name, row=n, item=row.get("C"), reason="Invalid row"))
        counts = Counter((r["region"], r["item"]) for r in rows)
        good = []
        for row in rows:
            if counts[row["region"], row["item"]] > 1:
                skipped.append(dict(sheet=row["sheet"], row=row["row"], item=row["item"], reason="Duplicate"))
            else:
                good.append(row)
        return good, skipped, years


def record(name, n, row, years):
    code = row.get("A")
    item = row.get("C")
    if (set(row) != set("ABCDEFGH") or code not in range(len(REGIONS)) or
            row["B"] != list(REGIONS.values())[int(code)] or not isinstance(item, str)):
        raise ValueError("Bad region or missing data")
    crop, _, measure = item.rpartition(" - ")
    if not crop or measure not in ("Production (t)", "Crush (t)", "Farm gate value ($m)"):
        raise ValueError("Unknown measure")
    values = {}
    for year, col in zip(years, "DEFGH"):
        v = row[col]
        if v == "na" and name in ("Table 5", "Table 6"):
            v = None
        elif not isinstance(v, float) or v < 0:
            raise ValueError("Unknown estimate")
        values[year] = v
    return dict(sheet=name, row=n, region=row["B"], crop=crop, item=item,
                unit="AUD million" if measure.endswith("($m)") else "tonnes", values=values)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--crop", help="Part of a crop name")
    parser.add_argument("--region", help="Australia, state or territory name or abbreviation")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        crop = clean(args.crop or "").casefold()
        if args.crop is not None and not crop:
            raise Invalid("Supply non-blank crop text")
        region = None
        if args.region is not None:
            regions = {label.casefold(): full for key, full in REGIONS.items() for label in (key, full)}
            region = regions.get(clean(args.region).casefold())
            if not region:
                raise Invalid("Choose a region from " + ", ".join(REGIONS))
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=20, max_bytes=900_000)
        url, period, released = latest(page, today)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=period)
        meta.update(index_url=URL, released=released.isoformat(), stale=(today-released).days > 400,
                    attribution=CREDIT, note=NOTE)
        payload, _, _ = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=25, max_bytes=6_000_000)
        rows, skipped, years = workbook(payload, period, released)
        results = [r for r in rows if crop in r["crop"].casefold() and (not region or region == r["region"])]
        meta.update(years=years, total=len(rows)+len(skipped), matched=len(results), skipped=skipped,
                    skipped_count=len(skipped), partial=bool(skipped), paging_complete=True)
        if not results:
            return error_envelope(6 if skipped else 2, "No verified matching estimates. " + NOTE, meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, ET.ParseError, zipfile.BadZipFile,
            RuntimeError, EOFError, OSError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify ABS horticulture: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", ""), file=sys.stderr)
    else:
        print("Released", m["released"], "STALE (over 400 days)" if m["stale"] else "")
        print(m["note"], m["matched"], "matches in", m["total"], "source rows")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        print("Region", "Item", *m["years"], sep=" | ")
        for row in data["results"]:
            print(row["region"], row["item"], *("na" if v is None else v for v in row["values"].values()), sep=" | ")
        print(m["licence"], m["attribution"], m["source_url"], "Retrieved " + m["retrieved_at"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
