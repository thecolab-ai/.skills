#!/usr/bin/env python3
"""Read annual Australian trade in services from ABS Tables 5 and 6."""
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
BASE = "/statistics/economy/international-trade/international-trade-supplementary-information-calendar-year/"
URL = f"https://{HOST}{BASE}latest-release"
OWNER = "Australian Bureau of Statistics"
LICENCE = "© Commonwealth of Australia. ABS CC BY 4.0 with third-party exclusions."
FLOWS = {"exports": (5, "Credits"), "imports": (6, "Debits")}
NOTE = ("Current prices, balance of payments basis. Imports are signed debits. "
        "np means withheld. Zero may be rounded. Groups overlap. Use published totals.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(text.split())


def latest(page, today, number, flow):
    if "</html>" not in page or re.search(r"""rel=['"]next""", page, re.I):
        raise ValueError("Incomplete index")
    period, = re.findall(r'Reference period</div><div class="field__item">(20[0-9]{2})</div>', page)
    stamp, = re.findall(r'Released</div><div class="field__item"> *([0-9/]+)</div>', page)
    released = datetime.strptime(stamp, "%d/%m/%Y").date()
    if released > today or released.isoformat() < f"{int(period)+1}-01-01":
        raise ValueError("Inconsistent release date")
    label = f"Table {number}. International trade in services, {flow.lower()}, calendar year by country and service, $m"
    path, = re.findall(r'<a href="([^"]+)" aria-label="Download - ' + re.escape(label) + r' xlsx [^"]+"', page)
    if path != BASE + period + f"/53680550040{number}.xlsx":
        raise ValueError("Unexpected workbook link")
    return "https://" + HOST + path, period, released


def xml(book, path):
    raw = book.read("xl/" + path)
    if b"<!DOCTYPE" in raw:
        raise ValueError("Unexpected XML declarations")
    return ET.fromstring(re.sub(rb"<row\b[^<>]*/>", b"", raw))


def cells(book, path, strings):
    rows = {}
    sheet = xml(book, path)
    if any(col.get("hidden") in ("1", "true") for col in sheet.findall("./{*}cols/{*}col")):
        raise ValueError("Hidden columns")
    for row in sheet.findall("./{*}sheetData/{*}row"):
        n = int(row.attrib["r"])
        if not 1 <= n <= 10000:
            raise ValueError("Invalid row index")
        if n in rows:
            raise ValueError("Duplicate row")
        values = {}
        for cell in row.findall("{*}c"):
            ref = cell.attrib["r"]
            col = ref.rstrip("0123456789")
            if not re.fullmatch("[A-Z]{1,3}", col) or ref != col + str(n) or col in values:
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
            rows[n] = {} if row.get("hidden") in ("1", "true") else values
    return rows


def workbook(payload, period, released, number, flow, year):
    with zipfile.ZipFile(io.BytesIO(payload)) as book:
        if (len(book.namelist()) != len(set(book.namelist())) or
                sum(f.file_size for f in book.infolist()) > 12_000_000):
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
        title = "International Trade: Supplementary Information, Calendar Year, " + period
        release = index[3]["A"].split("(Canberra time) ")
        if (index[2]["A"] != title or len(release) != 2 or
                datetime.strptime(release[1], "%d %B %Y").date() != released):
            raise ValueError("Workbook and release differ")
        names = [f"Table {number}.{i}" for i in range(1, 14)]
        if set(sheets) != {"Contents", *names}:
            raise ValueError("Unexpected service sheets")
        tables, positions, notes = [], set(), {}
        for pos, name in enumerate(names, 7):
            table = cells(book, sheets[name], strings)
            service = table[6]["A"]
            label = f"International Trade in Services, {flow}, Calendar Year by Country and Service, $m - {service}"
            heading = re.sub(r"( \([a-z]\))+$", "", table[4]["A"])
            if (not service or table[2]["A"] != title or heading.casefold() != f"{name} {label}".casefold()
                    or index[pos]["C"].casefold() != label.casefold()):
                raise ValueError(f"{name} inconsistent title or units")
            if name == names[-1] and service != "Services " + flow:
                raise ValueError("Missing overall total")
            cols = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
            columns = list(cols[1:]) + ["A" + c for c in cols]
            years = list(range(2000, int(period) + 1))
            if len(years) > len(columns) or table[7] != {"A": "Countries", **dict(zip(columns, years))}:
                raise ValueError(f"{name} changed year headings")
            if year not in years:
                raise Invalid(f"Choose a calendar year from {years[0]} to {period}")
            column = columns[years.index(year)]
            footer, = [n for n, r in table.items() if r.get("A") == "- nil or rounded to zero (including null cells)."]
            if not table[max(table)]["A"].startswith("© Commonwealth of Australia"):
                raise ValueError(f"Incomplete {name}")
            notes[name] = [r["A"] for n, r in table.items() if footer <= n < max(table)]
            data = {n: r for n, r in table.items() if 8 <= n < footer}
            positions.update(data)
            tables.append((name, service, data))
    rows, skipped = [], []
    for name, service, data in tables:
        counts = Counter(r.get("A") for r in data.values())
        for n in sorted(positions):
            row = data.get(n, {})
            partner, v = row.get("A"), row.get(column)
            withheld = v == "np" and "np not available for publication." in notes[name]
            if (not isinstance(partner, str) or not partner or counts[partner] > 1
                    or not (withheld or isinstance(v, float) and v.is_integer())):
                skipped.append(dict(sheet=name, row=n, country=partner, reason="Missing, duplicate or unreadable entry"))
                continue
            rows.append(dict(sheet=name, row=n, country=partner, service=service,
                             year=year, aud_million=None if withheld else int(v), marker="np" if withheld else None))
    if not rows:
        raise ValueError("No verifiable data")
    return rows, skipped, notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("direction", choices=FLOWS)
    parser.add_argument("--country", help="Part of the published partner or group name")
    parser.add_argument("--service", help="Part of the service name")
    parser.add_argument("--year", type=int, help="Calendar year, default latest")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        number, flow = FLOWS[args.direction]
        country, service = (clean(x or "").casefold() for x in (args.country, args.service))
        if (args.country is not None and not country) or (args.service is not None and not service):
            raise Invalid("Supply non-blank filters")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=20, max_bytes=900_000)
        url, period, released = latest(page, today, number, flow)
        year = int(period) if args.year is None else args.year
        payload, _, _ = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=25, max_bytes=3_000_000)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=period)
        meta.update(index_url=URL, released=released.isoformat(), stale=(today-released).days > 400,
                    direction=args.direction, flow=flow, year=year, unit="AUD million", note=NOTE)
        rows, skipped, notes = workbook(payload, period, released, number, flow, year)
        results = [r for r in rows if country in r["country"].casefold() and service in r["service"].casefold()]
        meta.update(total=len(rows)+len(skipped), matched=len(results), skipped=skipped,
                    skipped_count=len(skipped), partial=bool(skipped), paging_complete=True,
                    footnotes={r["sheet"]: notes[r["sheet"]] for r in results})
        if not results:
            return error_envelope(6 if skipped else 2, "No verified matching service or partner", meta)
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
        return error_envelope(6, f"Cannot verify ABS trade in services: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", ""), file=sys.stderr)
    else:
        print("Released", m["released"], "STALE (over 400 days)" if m["stale"] else "")
        print("Australia", m["direction"], m["flow"], m["year"], m["unit"])
        print(m["note"], m["matched"], "matches in", m["total"], "source rows")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print(row["sheet"], row["country"], row["service"], row["marker"] or row["aud_million"], sep=" | ")
        for note in dict.fromkeys(t for items in m["footnotes"].values() for t in items):
            print(note)
        print(m["licence"], m["source_url"], "Retrieved " + m["retrieved_at"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
