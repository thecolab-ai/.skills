#!/usr/bin/env python3
"""Read Australia's livestock export workbook for a month, calendar year or financial year."""
import html
import argparse
import calendar
from datetime import date, datetime
import io
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.agriculture.gov.au"
PAGE = ("https://" + HOST + "/export/controlled-goods/live-animals/"
        "live-animal-export-statistics/livestock-exports-by-market")
OWNER = "Department of Agriculture, Fisheries and Forestry"
HEADERS = ["State", "Load Port", "Country", "Mode", "Species", "End Use",
           "Quantity", "Month", "Year", "Fin Year"]
FILTERS = ("state", "port", "country", "mode", "species", "end_use")
SIZE = 20


class Invalid(Exception):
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


def download(page):
    links = re.findall(r'href="([^"]+\.xlsx)"', page)
    if len(links) != 1 or not re.fullmatch(
            r"/sites/default/files/documents/all-livestock-exports-[\w-]+\.xlsx", links[0]):
        raise ValueError("Expected one livestock workbook")
    return "https://" + HOST + links[0]


def period_label(value):
    # Keep separators intact so an incomplete month cannot turn into a whole year.
    return re.sub(r"[‐‑‒–—―−]", "-", value.strip().strip("\"'‘’“”"))


def xml(archive, path):
    if archive.namelist().count(path) != 1 or archive.getinfo(path).file_size > 5_000_000:
        raise ValueError("Missing, repeated or oversized workbook part")
    raw = archive.read(path)
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ValueError("Unexpected XML declarations")
    return ET.fromstring(raw)


def sheet(body):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        if [p for p in archive.namelist() if re.fullmatch(r"xl/worksheets/[^/]+\.xml", p)] != [
                "xl/worksheets/sheet1.xml"]:
            raise ValueError("Expected one worksheet")
        strings = ["".join(si.itertext()) for si in xml(archive, "xl/sharedStrings.xml")]
        doc = xml(archive, "xl/worksheets/sheet1.xml")
    ref = doc.find("{*}autoFilter").attrib["ref"]
    last = int(re.fullmatch(r"C12:L(\d+)", ref)[1])
    table = {}
    for row in doc.find("{*}sheetData"):
        i = int(row.attrib["r"])
        if i < 9 or i == 11:
            continue
        cells = {}
        addresses = set()
        for cell in row.findall("{*}c"):
            key = cell.attrib["r"]
            if key in addresses:
                cells[key] = ""
                continue
            addresses.add(key)
            raw = cell.findtext("{*}v")
            if raw is None and cell.find("{*}f") is None:
                continue
            kind = cell.get("t", "n")
            if (cell.find("{*}f") is not None or not raw or not raw.isdecimal()
                    or kind not in ("s", "n")
                    or kind == "s" and int(raw) >= len(strings)):
                cells[key] = ""
            else:
                cells[key] = strings[int(raw)].strip() if kind == "s" else raw
        if not cells and not 13 <= i <= last:
            continue
        labels = {9: "D", 10: "C"}.get(i, "CDEFGHIJKL")
        keys = [f"{letter}{i}" for letter in labels]
        if i in table or set(cells) - set(keys) or (i <= 12 and not all(cells.get(k) for k in keys)):
            raise ValueError(f"Incomplete or changed row {i}")
        table[i] = [cells.get(k, "") for k in keys]
    if last < 13 or last > 10000 or list(table) != [9, 10, *range(12, last + 1)] or table[12] != HEADERS:
        raise ValueError("Workbook heading, filter range or row count changed")
    return table


def parse(body, today):
    table = sheet(body)
    first, final = map(int, re.fullmatch(r"All Livestock Exports (\d{4}) to (\d{4})", table[9][0]).groups())
    label = re.search(r"correct as at (\d{1,2} [A-Za-z]+ \d{4})", table[10][0])
    as_of = datetime.strptime(label[1], "%d %B %Y").date()
    if as_of > today or as_of.year != final or first > final or final-first > 25:
        raise ValueError("Inconsistent report date")
    expected = {f"{y}-{m:02}" for y in range(first, final+1)
                for m in range(1, (as_of.month if y == final else 12)+1)}
    seen = {}
    rows = []
    for i, values in table.items():
        if i <= 12:
            continue
        number, month, year, fy = values[6:]
        period = None
        if month and month in calendar.month_abbr and re.fullmatch("[0-9]{4}", year):
            m = list(calendar.month_abbr).index(month)
            start = int(year) - (m < 7)
            if fy == f"{start}-{(start+1)%100:02}" and f"{year}-{m:02}" in expected:
                period = f"{year}-{m:02}"
        row = dict(zip(FILTERS, values[:6]), month=period, financial_year=fy)
        key = (period, *values[:6])
        # A damaged quantity does not erase the identity of a repeated group.
        identified = period and all(values[:6])
        if identified and key in seen:
            # Neither quantity can be relied upon. Exclude both from totals.
            previous, original = seen[key]
            for position, duplicate in ((previous, original), (i, row)):
                duplicate.pop("head", None)
                duplicate["issue"] = f"Skipped row {position} ({row['port']}, {period}): duplicate export group"
        else:
            if identified:
                seen[key] = (i, row)
            if identified and number.isdecimal():
                row["head"] = int(number)
            else:
                row["issue"] = (f"Skipped row {i} ({row['port'] or 'unknown port'}, {period or 'unknown month'}): "
                                "missing or invalid export data")
        rows.append(row)
    if not any("head" in r for r in rows):
        raise ValueError("No verifiable rows. " + " ".join(r["issue"] for r in rows))
    if len(expected - {r["month"] for r in rows}) > sum(r["month"] is None for r in rows):
        raise ValueError("Months do not cover the published range")
    return as_of, rows


def read(url, **opts):
    raw, _, final = nzfetch.fetch_bytes(url, **opts)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested resource")
    return raw


def lookup(args):
    opts = dict(allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)
    page = read(PAGE, **opts).decode("utf-8-sig")
    if "</html>" not in page.lower() or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I):
        raise ValueError("Incomplete or paginated workbook listing")
    url = download(page)
    raw = read(url, **opts)
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    as_of, rows = parse(raw, today)
    latest = as_of.isoformat()[:7]
    period = args.financial_year or args.period or latest
    warnings = [r["issue"] for r in rows if "issue" in r]
    earliest = min(r["month"] for r in rows if r["month"])
    if args.financial_year:
        start = int(period[:4])
        matches = [r for r in rows if not r["month"] or r["financial_year"] == period]
        partial = earliest > f"{start}-07" or as_of < date(start + 1, 6, 30)
        period_type = "financial_year"
    else:
        matches = [r for r in rows if not r["month"] or r["month"].startswith(period)]
        partial = (period == str(as_of.year) and as_of.month < 12 or
                   latest.startswith(period) and as_of.day != calendar.monthrange(as_of.year, as_of.month)[1])
        period_type = "month" if "-" in period else "calendar_year"
    for name in FILTERS:
        value = getattr(args, name)
        if value is not None:
            value = plain(value)
            if (name == "species" and value in ("alpaca", "camel", "goat", "llama")
                    and not any(plain(r[name]) == value for r in matches)):
                value += "s"
            matches = [r for r in matches if not r[name] or plain(r[name]) == value]
    affected = any("issue" in r for r in matches)
    matches = [r for r in matches if "issue" not in r]
    if not matches and affected:
        raise ValueError("No verifiable matches. " + " ".join(warnings))
    if not matches:
        raise Invalid(f"No rows match in {earliest} to {latest}. "
                      "Check exact filters. Missing records do not mean zero exports.")
    offset = SIZE * (args.page - 1)
    if offset >= len(matches):
        raise Invalid(f"Page beyond {len(matches)} records")
    selected = matches[offset:offset+SIZE]
    more = offset + len(selected) < len(matches)
    meta = provenance(PAGE, OWNER, licence="CC BY 4.0 unless otherwise stated", latest_data=as_of.isoformat())
    meta.update(workbook_url=url, period=period, period_type=period_type, partial_period=partial, total=len(matches),
                total_head=None if affected else sum(r["head"] for r in matches), returned=len(selected),
                page=args.page, next_page=args.page+1 if more else None, paging_complete=not more,
                stale=(today-as_of).days > 70, note="Permit-based figures subject to revision.")
    result = result_envelope(selected, meta)
    if warnings:
        meta.update(partial=True, omitted=len(warnings))
        result["warnings"] = warnings
    return result


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    periods = parser.add_mutually_exclusive_group()
    periods.add_argument("--period", type=period_label, help="YYYY or YYYY-MM, default latest workbook month")
    periods.add_argument("--financial-year", type=period_label, help="YYYY-YY, July to June, e.g. 2025-26")
    parser.add_argument("--page", type=int, default=1, help="1-based, 20 rows per page")
    for field in FILTERS:
        parser.add_argument("--" + field.replace("_", "-"), help="exact, case-insensitive")
    meta = provenance(PAGE, OWNER)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.financial_year is not None:
            fy = args.financial_year
            if (not re.fullmatch(r"[0-9]{4}-[0-9]{2}", fy) or not 1 <= int(fy[:4]) < 9999
                    or (int(fy[:4]) + 1) % 100 != int(fy[-2:])):
                raise Invalid("Choose a July to June financial year such as 2025-26")
        if args.page < 1 or (args.period is not None and not re.fullmatch(
                r"[0-9]{4}(-(0[1-9]|1[0-2]))?", args.period)):
            raise Invalid("Choose a positive page and YYYY or YYYY-MM period")
        return lookup(args)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError,
            zipfile.BadZipFile, RuntimeError, zlib.error, EOFError) as exc:
        return error_envelope(6, f"Cannot verify livestock workbook: {exc}", meta)


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(OWNER, PAGE, "retrieved", m["retrieved_at"])
        print("As of", m["latest_data"], "(stale)" if m["stale"] else "", m["note"])
        for warning in data.get("warnings", []):
            print(warning)
        period = ("FY " if m["period_type"] == "financial_year" else "") + m["period"]
        print(period, "(partial)" if m["partial_period"] else "", "unknown" if m["total_head"] is None else m["total_head"],
              "head across", m["total"], "matching rows. Showing", m["returned"],
              "on page", m["page"], "next", m["next_page"] or "none")
        print("Month | FY | State | Load port | Country | Mode | Species | End use | Head")
        for r in data["results"]:
            print(r["month"], r["financial_year"], *(r[k] for k in FILTERS), r["head"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
