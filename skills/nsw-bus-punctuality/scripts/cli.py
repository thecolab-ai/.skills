#!/usr/bin/env python3
"""Read monthly Sydney metropolitan bus contract on-time running figures."""
import argparse
import html
from datetime import date, datetime, timedelta, timezone
import io
import json
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Transport for NSW"
HOST = "opendata.transport.nsw.gov.au"
URL = "https://opendata.transport.nsw.gov.au/data/api/3/action/package_show?id=buses-on-time-running"
BASE = "https://opendata.transport.nsw.gov.au/data/dataset/70484366-0990-4398-9b14-2a1885dae46b/resource/"
IDS = {"sydney": "1c729804-50ea-44fb-9709-446bf157ce6f", "outer": "9761da36-eaaa-4c2b-ab2a-018ccacdc977"}
ZONE = "Australia/Sydney"
NOTE = ("Monthly on-time running under the bus contracts. Blank results are unknown. "
        "Operator and contract labels can change. No route or individual bus performance.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def search_key(value):
    return re.sub(r"[\W_]+", " ", plain(value)).strip()


def workbook(body):
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        if sum(f.file_size for f in z.infolist()) > 4000000:
            raise ValueError("Unexpected workbook size")
        book = ET.fromstring(z.read("xl/workbook.xml"))
        if len(book.find("{*}sheets")) != 1 or book.find("{*}workbookPr").get("date1904", "0") != "0":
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
                value = None
            elif kind == "s":
                value = strings[int(value)] if value.isdecimal() and int(value) < len(strings) else None
            cells[key] = value
        if cells:
            rows.append((number, cells))
    return rows


def parse(rows, args, current, meta):
    # The outer contract and operator columns start one column further right.
    columns = "BCDEFGHIJKLMNO" if args.area == "outer" else "ABCDEFGHIJKLMN"
    blocks = {}
    skipped = {}
    months = []
    footnote = None
    for number, cells in rows:
        code, name = (cells.get(c + number) for c in columns[:2])
        if code == "Contract" and name == "Operator":
            start = date(1899, 12, 30) + timedelta(days=int(cells[columns[2] + number]))
            if start.year < 2023 and not blocks:
                continue
            if set(cells) != {c + number for c in columns[:len(cells)]}:
                raise ValueError("Unexpected monthly columns")
            months = []
            seen = set()
            for i, col in enumerate(columns[2:len(cells)], 1):
                day = date(1899, 12, 30) + timedelta(days=int(cells[col + number]))
                if day != date(start.year, i, 1):
                    raise ValueError("Misaligned calendar months")
                month = day.isoformat()[:7]
                if month in blocks or month > current:
                    raise ValueError("Repeated or future reporting month")
                blocks[month] = {}
                skipped[month] = []
                months.append((month, col))
        elif months:
            if len(cells) == 1 and (code == "No Data Collected" or
                                    (code or name or "").startswith("January 2018 result")):
                continue
            if len(cells) == 1 and (code or "").startswith("* Calculation"):
                footnote = code
                continue
            if (code == "Contract" or name == "Operator" or
                    set(cells) - {c + number for c in columns[:2+len(months)]}):
                raise ValueError("Unrecognised contract row")
            if not re.fullmatch(r"\*?[A-Z]+[0-9]+", code or ""):
                for month, col in months:
                    skipped[month].append(f"row {number} ({code or name or 'missing contract'})")
                continue
            contract = code.removeprefix("*")
            for month, col in months:
                key = col + number
                if contract in seen:
                    previous = blocks[month].pop(contract, None)
                    if previous:
                        skipped[month].append(f"{previous['contract']} {previous['cell']} duplicate")
                    skipped[month].append(f"{code} {key} duplicate")
                    continue
                if not name:
                    skipped[month].append(f"row {number} ({code} missing operator)")
                    continue
                rate = None
                if key in cells:
                    try:
                        rate = float(cells[key])
                    except (TypeError, ValueError):
                        rate = None
                    if rate is None or not 0 <= rate <= 1:
                        skipped[month].append(f"{code} {key} invalid percentage")
                        continue
                blocks[month][contract] = dict(contract=code, operator=name, month=month,
                                               on_time_percent=round(100*rate, 3) if rate is not None else None,
                                               cell=key)
            seen.add(contract)
    if not blocks or any(not values and not skipped[m] for m, values in blocks.items()):
        raise ValueError("Missing monthly contract results")
    latest = max(blocks)
    end = datetime.strptime(latest, "%Y-%m")
    now = datetime.strptime(current, "%Y-%m")
    first = min(blocks)
    expected = 12*(end.year-int(first[:4])) + end.month
    if first > "2024-01" or len(blocks) != expected:
        raise ValueError(f"Missing monthly columns from {first}")
    warning = NOTE
    if 12*(now.year-end.year) + now.month-end.month > 2:
        warning += " Possibly stale release more than two months behind."
    selected = args.month if args.month is not None else latest
    if selected not in blocks:
        raise Invalid(f"Use YYYY-MM from {first} through {latest}")
    entries = blocks[selected]
    rows = []
    for contract, record in entries.items():
        if record["contract"].startswith("*"):
            if not footnote:
                raise ValueError("Missing contract footnote")
            record["footnote"] = footnote
        if args.contract and contract != args.contract.upper().removeprefix("*"):
            continue
        if args.operator and search_key(args.operator) not in search_key(record["operator"]):
            continue
        rows.append(record)
    meta.update(latest_data=latest, month=selected, timezone=ZONE, area=args.area,
                total=len(entries), returned=len(rows), paging_complete=True, warning=warning)
    if skipped[selected]:
        omissions = skipped[selected]
        meta.update(partial=True, skipped=len(omissions), skipped_records=omissions)
        meta["warning"] += f" Skipped {len(omissions)} records in {selected}. " + ", ".join(omissions)
        if not rows:
            raise ValueError(meta["warning"])
    if not rows:
        raise Invalid("No matching contract or operator in this month")
    return result_envelope(rows, meta)


def checked_bytes(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or unquote(actual.path).rstrip("/") != unquote(expected.path).rstrip("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested dataset or query")
    return body


def catalogue():
    raw = checked_bytes(URL, timeout=16, max_bytes=300_000, allowed_hosts={HOST},
                        expect_json=True, accept="application/json,*/*")
    return json.loads(raw)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("area", choices=IDS)
    parser.add_argument("--month", help="YYYY-MM from January 2023, default latest")
    parser.add_argument("--operator", type=str.strip, help="part of operator name")
    parser.add_argument("--contract", type=str.strip, help="exact contract code")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if (args.operator is not None and not search_key(args.operator)) or args.contract == "":
            raise Invalid("Empty operator or contract filter")
        package = catalogue()
        uid = IDS[args.area]
        record, = (r for r in package["result"]["resources"] if r["id"] == uid)
        url = record["url"]
        if (package["success"] is not True or record["format"] != "XLSX"
                or not re.fullmatch(re.escape(BASE + uid) + r"/download/[A-Za-z0-9_-]+\.xlsx", url)):
            raise ValueError("Changed resource metadata")
        modified = datetime.fromisoformat(record["last_modified"]).date()
        if modified > datetime.now(timezone.utc).date():
            raise ValueError("Future resource date")
        meta.update(source_url=url, catalogue_url=URL, file_modified=str(modified))
        body = checked_bytes(url, timeout=16, max_bytes=1000000, allowed_hosts={HOST})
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
            zipfile.BadZipFile, zlib.error, ET.ParseError, RuntimeError) as exc:
        return error_envelope(6, f"Cannot verify bus performance workbook: {exc}", meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, data["meta"]["source_url"])
        print("{month} Australia/Sydney | latest {latest_data} | file {file_modified} | retrieved {retrieved_at} | "
              "{returned} of {total} contracts\n{warning}".format(**data["meta"]))
        for row in data["results"]:
            value = row["on_time_percent"]
            print(row["contract"], row["operator"], "unknown" if value is None else f"{value}%",
                  row["cell"], row.get("footnote", ""))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
