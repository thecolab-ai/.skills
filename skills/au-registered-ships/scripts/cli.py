#!/usr/bin/env python3
"""Search the Australian Maritime Safety Authority vessel register download."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
import io
import json
from pathlib import Path
import re
import sys
import time
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import zipfile
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.amsa.gov.au"
URL = "https://www.amsa.gov.au/vessels-operators/ship-registration/list-registered-ships"
OWNER = "Australian Maritime Safety Authority"
LICENCE = "© Australian Maritime Safety Authority 2020. CC BY 4.0 for covered material"
COLUMNS = ["Ship name", "Official number", "IMO number", "Length", "Year of completion", "Type", "Home port", "Status"]
PAGE_SIZE = 25
NOTE = ("Dated workbook. Changes since publication unknown. No ownership, register assignment, "
        "position or certified status. Missing IMO numbers and blank or zero years are unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def download_link(page, today):
    if "</html>" not in page or "Length (metres)" not in page:
        raise ValueError("Incomplete register page or length unit unknown")
    (path, stamp), = re.findall(
        r'Download the complete <a href="(/sites/default/files/[a-zA-Z0-9-]*list-of-registered-ships-'
        r'(\d{1,2}\.\d{1,2}\.\d{4})\.xlsx)">list of registered ships</a>', page)
    updated, = re.findall(r'Last updated: (\d{1,2} [A-Za-z]+ \d{4})</div>', page)
    edited = datetime.strptime(updated, "%d %B %Y").date()
    dated = datetime.strptime(stamp, "%d.%m.%Y").date()
    if edited > today or dated > today:
        raise ValueError("Future page or workbook date")
    return "https://" + HOST + path, dated, edited


def value(cell, strings):
    if cell.find("{*}f") is not None:
        raise ValueError("Unexpected formula in ship data")
    raw = cell.findtext("{*}v")
    if raw is None:
        if cell.get("r", "").startswith(("C", "E")) and cell.get("t") is None:
            return ""
        raise ValueError("Missing stored value")
    if cell.get("t") == "s":
        if not raw.isdigit() or int(raw) >= len(strings):
            raise ValueError("Invalid shared string reference")
        return strings[int(raw)]
    if cell.get("t", "n") != "n":
        raise ValueError("Unexpected workbook cell type")
    return raw


def worksheet(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        if len(set(archive.namelist())) != len(archive.namelist()):
            raise ValueError("Ambiguous workbook parts")

        def xml(path):
            if archive.getinfo(path).file_size > 8_000_000:
                raise ValueError("Oversized register part")
            return ET.fromstring(archive.read(path))

        sheet, = xml("xl/workbook.xml").findall("{*}sheets/{*}sheet")
        if sheet.get("name") != "Export":
            raise ValueError("Expected the Export worksheet")
        strings = ["".join(s.itertext()) for s in xml("xl/sharedStrings.xml")]
        root = xml("xl/worksheets/sheet1.xml")
        table = xml("xl/tables/table1.xml")
    data = root.find("{*}sheetData")
    dimension = root.find("{*}dimension")
    if (data is None or len(data) < 1 or dimension is None
            or dimension.get("ref") != f"A1:H{len(data)}" or table.get("ref") != dimension.get("ref")
            or [c.get("name") for c in table.findall("{*}tableColumns/{*}tableColumn")] != COLUMNS):
        raise ValueError("Unexpected columns, empty or truncated worksheet")
    for number, row in enumerate(data, 1):
        if row.get("r") != str(number):
            raise ValueError("Unexpected row sequence")
        cells = {}
        officials = set()
        problem = None
        for cell in row:
            ref = cell.get("r", "")
            if not re.fullmatch(f"[A-H]{number}", ref):
                problem = "Invalid or repeated cell"
                continue
            try:
                text = value(cell, strings).strip()
            except ValueError as exc:
                problem = str(exc)
                continue
            if ref[0] == "B":
                officials.add(text)
            if ref[0] in cells:
                problem = "Invalid or repeated cell"
                continue
            cells[ref[0]] = text
        ordered = [cells.get(k) for k in "ABCDEFGH"]
        if number == 1:
            if problem or ordered != COLUMNS:
                raise ValueError("Changed ship register headers")
        else:
            yield number, ordered, problem, officials


def ship(values, dated):
    name, official, imo, length, year, kind, port, status = values
    if (not name or not kind or not port or status not in ("Registered", "Provisional")
            or not re.fullmatch("[0-9]{6}", official or "")
            or (imo and not re.fullmatch("[0-9]{7}", imo))):
        raise ValueError("Missing or invalid ship details")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", length or "") or not 0 < float(length) < 1000:
        raise ValueError("Invalid ship length")
    if year not in (None, "", "0") and (not re.fullmatch("[0-9]{4}", year) or int(year) > dated.year):
        raise ValueError("Invalid completion year")
    return dict(ship_name=name, official_number=official, imo_number=imo or None, length_metres=float(length),
                completion_year=int(year) if year and year != "0" else None,
                vessel_type=kind, home_port=port, registration_status=status)


def parse(blob, dated):
    records = list(worksheet(blob))
    # Withhold every use of a repeated identifier, even if one row is damaged.
    counts = Counter(official for _, _, _, officials in records for official in officials)
    rows, skipped = [], []
    for number, values, problem, _ in records:
        name, official = values[:2]
        try:
            if problem:
                raise ValueError(problem)
            if official and counts[official] > 1:
                raise ValueError("Repeated official number")
            rows.append(ship(values, dated))
        except ValueError as exc:
            skipped.append(dict(row=number, ship_name=name, official_number=official, reason=str(exc)))
    return rows, skipped


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000,
                                         expect_json=False)
    if not isinstance(final, str) or final.split("#", 1)[0].removesuffix("/") != url:
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def lookup(args):
    name, port, kind = plain(args.name), plain(args.home_port), plain(args.vessel_type)
    if any(raw is not None and not term for raw, term in
           ((args.name, name), (args.home_port, port), (args.vessel_type, kind))):
        raise InputError("Supply a ship name, home port or vessel type")
    if args.official is not None and not re.fullmatch("[0-9]{6}", args.official):
        raise InputError("Use a six-digit official number")
    imo = None
    if args.imo is not None:
        match = re.fullmatch(r"(?:IMO\s*)?([0-9]{7})", args.imo.strip(), re.I)
        if not match:
            raise InputError("Use a seven-digit IMO number")
        imo = match[1]
    if args.page < 1:
        raise InputError("Pages start at 1")
    page = fetch_text(URL)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    url, dated, edited = download_link(page, today)
    time.sleep(10)
    blob, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=20, max_bytes=3_000_000,
                                          expect_json=False)
    if not isinstance(final, str) or final.split("#", 1)[0].removesuffix("/") != url:
        raise ValueError("Redirect changed the dated workbook")
    rows, skipped = parse(blob, dated)
    matches = [r for r in rows if (not name or name in plain(r["ship_name"]))
               and (not port or port == plain(r["home_port"]))
               and (not kind or kind in plain(r["vessel_type"]))
               and (not args.status or args.status == r["registration_status"])
               and (not args.official or args.official == r["official_number"])
               and (not imo or imo == r["imo_number"])]
    start = (args.page - 1) * PAGE_SIZE
    selected = matches[start:start + PAGE_SIZE]
    pages = max(1, (len(matches) + PAGE_SIZE - 1) // PAGE_SIZE)
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=dated.isoformat())
    warning = NOTE
    if (today - dated).days > 60:
        warning += " Workbook over 60 days old. Registration may have changed."
    meta.update(index_url=URL, index_updated=edited.isoformat(), workbook_rows=len(rows) + len(skipped),
                partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                total=len(matches), returned=len(selected), page=args.page, pages=pages,
                next_page=args.page + 1 if args.page < pages else None, paging_complete=pages == 1, warning=warning)
    if not rows and not skipped and args.page == 1:
        meta["warning"] += " No ships listed in this workbook. Registration unknown."
        return result_envelope([], meta)
    if not selected:
        if skipped:
            return error_envelope(6, "Cannot verify requested results in partial register. Registration unknown.", meta)
        message = "Page outside matching ships" if matches else "No matching ship in this download. Current registration unknown."
        return error_envelope(2, message, meta)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="ship name substring")
    parser.add_argument("--home-port", help="exact home port")
    parser.add_argument("--type", dest="vessel_type", help="vessel type substring")
    parser.add_argument("--status", type=str.title, choices=("Registered", "Provisional"))
    parser.add_argument("--official", help="six-digit official number")
    parser.add_argument("--imo", help="seven digits with optional IMO prefix")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, ET.ParseError, zipfile.BadZipFile, zlib.error, RuntimeError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify AMSA register: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))

    meta = data["meta"]
    if "--json" not in argv and meta.get("partial"):
        print(f"Partial register, {meta['skipped_count']} skipped", file=sys.stderr)
        for item in meta["skipped"]:
            print("Row", item["row"], item["ship_name"] or "unknown ship",
                  item["official_number"] or "unknown number", item["reason"], file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | {meta['source_url']} | workbook dated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total']} matches | page {meta['page']} of {meta['pages']} | {meta['warning']}")
        print(LICENCE)
        for r in data["results"]:
            print(r["ship_name"], r["registration_status"], r["vessel_type"], r["home_port"],
                  "official " + r["official_number"], "IMO " + (r["imo_number"] or "unknown"),
                  f"{r['length_metres']} m", f"completed {r['completion_year'] or 'unknown'}", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
