#!/usr/bin/env python3
"""Find enterprise agreements in one Fair Work Commission annual list."""
import argparse
import html
import unicodedata
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "https://www.fwc.gov.au"
SOURCE = HOST + "/work-conditions/enterprise-agreements/find-enterprise-agreement"
OWNER = "Fair Work Commission"
LICENCE = "Commonwealth copyright. Restricted reproduction."
NOTE = ("Annual list only. Missing fields are unknown. Dates may be out of order or outside the "
        "report year. Coverage, current operation, termination and pay rates unknown.")
HEADERS = ["Agreement Title", "Agreement ID", "Version", "Print ID", "Matter Number",
           "Industry", "Operative Date", "Expiry Date"]


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def title_key(text):
    return " ".join(plain(text).replace("(", " ").replace(")", " ").split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv, today):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", type=int, help="annual report year from 2021")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--title", help="part of the agreement title")
    group.add_argument("--id", help="exact agreement ID, print ID or matter number")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not 2021 <= args.year <= today.year:
        raise InvalidInput("Use a report year from 2021 through the current year")
    args.term = plain(args.title) if args.title is not None else args.id.strip().casefold()
    if not 1 <= len(args.term) <= 200 or not args.term.isprintable() or not any(c.isalnum() for c in args.term):
        raise InvalidInput("Use up to 200 printable characters including letters or digits")
    if not 1 <= args.limit <= 50 or not 0 <= args.offset < 100000:
        raise InvalidInput("Use limit 1–50 and offset 0–99999")
    return args


def period(label, year, today):
    match = re.fullmatch(r"List of Agreements\s+From (.+?) to (.+?)\s+Report generated on (.+)", label)
    if not match:
        raise ValueError("unrecognised report heading")
    start, end, generated = [datetime.strptime(t, "%d %B %Y").date() for t in match.groups()]
    if start != date(year, 1, 1) or end.year != year or not start <= end <= generated <= today:
        raise ValueError("wrong or inconsistent report period")
    return dict(period_start=start.isoformat(), period_end=end.isoformat(), generated=generated.isoformat())


def excel_date(value):
    if value is None:
        return None
    if not re.fullmatch("[0-9]{5}", value):
        raise ValueError("invalid Excel date")
    return (date(1899, 12, 30) + timedelta(days=int(value))).isoformat()


def row_label(row, number, strings):
    for column in "BA":
        cell = row.find(f"{{*}}c[@r='{column}{number}']")
        if cell is not None and cell.get("t") == "s" and cell.find("{*}f") is None:
            index = cell.findtext("{*}v") or ""
            if index.isdecimal() and len(index) <= 9 and int(index) < len(strings):
                if strings[int(index)].strip():
                    return strings[int(index)].strip()
    return "unknown"


def values(row, number, strings):
    cells = {}
    for c in row.findall("{*}c"):
        address = re.fullmatch(r"([A-H])" + str(number), c.get("r", ""))
        if not address or address[1] in cells or c.find("{*}f") is not None:
            raise ValueError("unexpected cell or formula")
        value = c.findtext("{*}v")
        kind = c.get("t", "n")
        if kind == "s" and value and value.isdecimal():
            value = strings[int(value)]
        elif kind != "n":
            raise ValueError("unexpected cell type")
        cells[address[1]] = (value or "").strip() or None
    return [cells.get(k) for k in "ABCDEFGH"]


def read_book(data, args, today):
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        if (len(book.namelist()) != len(set(book.namelist())) or
                sum(item.file_size for item in book.infolist()) > 20_000_000):
            raise ValueError("duplicate or oversized workbook parts")
        workbook = ET.fromstring(book.read("xl/workbook.xml"))
        sheet, = workbook.findall(".//{*}sheet")
        props = workbook.find("{*}workbookPr")
        if (sheet.get("name") != "List of Agreements"
                or props is not None and props.get("date1904", "0") not in ("0", "false")):
            raise ValueError("unexpected worksheet or date epoch")
        shared = ET.fromstring(book.read("xl/sharedStrings.xml"))
        strings = ["".join(t.itertext()) for t in shared.findall("{*}si")]
        xml = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    bounds = xml.find("{*}dimension").get("ref")
    rows = xml.findall("{*}sheetData/{*}row")
    if bounds != f"A1:H{len(rows)}" or len(rows) < 5:
        raise ValueError("incomplete worksheet")
    if any(row.get("r") != str(i) for i, row in enumerate(rows, 1)):
        raise ValueError("missing or repeated row")
    for i, row in enumerate(rows[:5], 1):
        fields = values(row, i, strings)
        if i == 2:
            info = period(fields[0], args.year, today)
        elif i == 5:
            if fields != HEADERS:
                raise ValueError("changed agreement columns")
        elif any(fields):
            raise ValueError("unexpected header data")

    # Explicit parentheses narrow a substring like "(NSW)" to the printed qualifier.
    normalize_title = plain if "(" in args.term or ")" in args.term else title_key
    matches, skipped = [], []
    count = 0
    last = 5
    for i, row in enumerate(rows[5:], 6):
        try:
            fields = values(row, i, strings)
            if not any(fields):
                # Ignore trailing formatting rows. Count internal gaps below.
                continue
            title, identifier, version, print_id, matter, industry, operative, expiry = fields
            if not title or not identifier:
                raise ValueError("missing title or agreement ID")
            start, end = excel_date(operative), excel_date(expiry)
        except (ValueError, IndexError) as exc:
            skipped.append(f"row {i} ({row_label(row, i, strings)}, {exc})")
        else:
            count += 1
            if args.title is not None:
                match = args.term in normalize_title(title)
            else:
                match = args.term in ((v or "").casefold() for v in (identifier, print_id, matter))
            if match:
                matches.append(dict(sheet_row=i, title=title, agreement_id=identifier, version=version,
                                    print_id=print_id, matter_number=matter, industry=industry,
                                    operative_date=start, expiry_date=end,
                                    expiry_before_operative=end < start if end and start else None))
        skipped.extend(f"row {gap} (blank)" for gap in range(last + 1, i))
        last = i
    if not count:
        raise ValueError("no verifiable agreement rows")
    return matches, dict(info, report_rows=count + len(skipped), partial=bool(skipped),
                         skipped=skipped, skipped_count=len(skipped))


def run(argv, today=None):
    url = SOURCE
    try:
        today = today or datetime.now(ZoneInfo("Australia/Melbourne")).date()
        args = arguments(argv, today)
        url = HOST + f"/documents/agreements/resources/agreements{args.year}.xlsx"
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.fwc.gov.au"}, timeout=20, max_bytes=2000000)
        if final.partition("#")[0].removesuffix("/") != url:
            raise ValueError("unexpected workbook redirect")
        rows, info = read_book(body, args, today)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=info["period_end"])
        meta.update(info, report_year=args.year, total=len(rows), offset=args.offset, warning=NOTE)
        end_date = date.fromisoformat(info["period_end"])
        if end_date < date(args.year, 12, 31) and (today - end_date).days > 45:
            meta["warning"] += " Incomplete annual coverage. The report ends over 45 days ago."
        if args.offset >= len(rows):
            if meta["partial"]:
                return error_envelope(6, "Cannot verify matches at this offset in a partial report.", meta)
            return error_envelope(2, "No matches at this offset in this annual report. Check title, year or ID.", meta)
        page = rows[args.offset:args.offset + args.limit]
        end = args.offset + len(page)
        meta.update(returned=len(page), next_offset=end if end < len(rows) else None, paging_finished=end == len(rows))
        return result_envelope(page, meta)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Australia/Melbourne timezone"
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, RuntimeError,
            ET.ParseError, zipfile.BadZipFile, zlib.error, OverflowError) as exc:
        code, message = 6, f"Cannot verify agreement report. {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print("{period_start} to {period_end} · generated {generated} · {returned} of {total} matches".format(**meta))
        print(meta["warning"])
        for row in data["results"]:
            print(" | ".join(f"{k}={v if v is not None else 'unknown'}" for k, v in row.items()))
        if meta["next_offset"] is not None:
            print("Continue with --offset", meta["next_offset"])
        print(OWNER, LICENCE, meta["source_url"], "retrieved", meta["retrieved_at"])
    if "--json" not in argv and meta.get("partial"):
        print("Partial report. Skipped", meta["skipped_count"], *meta["skipped"], file=sys.stderr)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
