#!/usr/bin/env python3
"""Read NSW Bureau of Crime Statistics and Research 12-month reoffending cohorts."""
import argparse
import html
import unicodedata
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
import io
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

BASE = "https://bocsar.nsw.gov.au"
URL = BASE + "/topic-areas/re-offending.html"
OWNER = "NSW Bureau of Crime Statistics and Research"
CREDIT = "Source: " + OWNER
OPTIONS = dict(timeout=15, max_bytes=2_000_000, allowed_hosts={"bocsar.nsw.gov.au"})
GROUPS = {
    "1": "Total young people with a proven court appearance, YJCs or caution",
    "2": "Total young people exiting sentenced custody",
    "4": "Total adults with a proven court appearance",
    "5": "Total adults exiting sentenced custody",
}
NOTE = ("Court appearances exclude custodial penalties. YJC means Youth Justice Conference. "
        "Table 4's title also mentions youth conferences and cautions, but its total row "
        "and the bureau's summary describe adults with a proven court appearance. "
        "Do not add these cohorts.")


def age_warning(days):
    return " The release is over 550 days old. Check for updates." if days > 550 else ""


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def release(page, today):
    stamp, = re.findall(r'Last updated:\s*</span>\s*<time datetime="([0-9-]+)"', page)
    path, through = next_link(page)
    latest = int(through) - 1
    updated = date.fromisoformat(stamp)
    if updated > today or updated.year != latest + 2:
        raise ValueError("Stale or inconsistent annual reoffending release")
    return stamp, BASE + path, latest


def next_link(page):
    link, = set(re.findall(r'href="(/content/dam/dcj/bocsar/documents/topic-areas/'
                           r're-offending/Reoffending_in_NSW_(\d{4})\.xlsx)"', page))
    return link


def worksheets(body):
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        def xml(path):
            if z.getinfo(path).file_size > 4_000_000:
                raise ValueError("Oversized workbook component")
            return ET.fromstring(z.read(path))

        book = xml("xl/workbook.xml")
        targets = {r.attrib["Id"]: r.attrib["Target"] for r in xml("xl/_rels/workbook.xml.rels")}
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t"))
                   for s in xml("xl/sharedStrings.xml")]

        def read_table(table):
            sheet, = [s for s in book.findall(".//{*}sheet") if s.get("name", "").startswith(table + ". ")]
            rid, = [v for k, v in sheet.items() if k.endswith("}id")]
            cells = {}
            for cell in xml("xl/" + targets[rid]).findall(".//{*}c"):
                ref = cell.attrib["r"]
                if not (re.fullmatch(r"A[0-9]+", ref) or re.fullmatch(r"[A-Z]+(?:6|8|9|10|1[3-8])", ref)):
                    continue
                value = cell.findtext("{*}v")
                if value is None:
                    continue
                if ref in cells:
                    cells[ref] = "unknown"
                    continue
                if cell.get("t") == "s" and value.isdecimal():
                    index = int(value) if len(value) < 8 else len(strings)
                    value = strings[index] if index < len(strings) else "unknown"
                elif cell.get("t", "n") != "n":
                    value = "unknown"
                cells[ref] = " ".join(value.split())
            return cells

        tables = {}
        for table in GROUPS:
            try:
                tables[table] = read_table(table)
            except (ValueError, KeyError, IndexError, ET.ParseError, zipfile.BadZipFile, zlib.error):
                # The remaining worksheets can still be checked independently.
                continue
        return tables


def column(year):
    index = year - 2000 + 2
    return ("" if index < 26 else chr(64 + index // 26)) + chr(65 + index % 26)


def cohort(cells, table, latest, year, gender=None):
    expected = {"A1": f"NSW Reoffending Database January 2000 to March {latest+2}",
                "A3": f"Table {table}.", "A7": GROUPS[table], "B6": "Reoffended within 12 months",
                "B8": "Number Reoffending", "B9": "% reoffending", "B10": "Total"}
    expected.update({column(y) + "6": str(y) for y in range(2000, latest + 1)})
    if (any(cells.get(k) != v for k, v in expected.items()) or column(latest + 1) + "6" in cells
            or ("without a custodial penalty" if table in ("1", "4") else "released from sentenced custody")
            not in cells["A4"]):
        raise ValueError(f"Changed cohort or year headings in Table {table}")
    selection, = [v for v in cells.values() if v.startswith("1. This table shows")]
    definition, = [v for v in cells.values() if v.startswith("2. A person is considered")]
    if "within 12 months" not in definition or "within 15 months" not in definition:
        raise ValueError("Changed follow-up period")
    start = {None: 8, "female": 13, "male": 16}[gender]
    if gender:
        if (cells.get("A12") != "Gender" or cells.get(f"A{start}") != gender.title()
                or any(cells.get(f"B{start+i}") != cells[f"B{8+i}"] for i in range(3))):
            raise ValueError(f"Changed gender headings in Table {table}")
    count, rate, total = [cells.get(column(year) + str(start + i), "") for i in range(3)]
    n = int(count) if count.isdecimal() else None
    size = int(total) if total.isdecimal() else None
    if gender:
        for subgroup, suffix in ((n, "8"), (size, "10")):
            overall = cells.get(column(year) + suffix, "")
            if subgroup is not None and overall.isdecimal() and subgroup > int(overall):
                raise ValueError(f"Gender subgroup exceeds total in Table {table}")
    fraction = Decimal(rate) if re.fullmatch(r"[01](?:\.\d+)?", rate) else None
    if n is not None and size is not None and n > size:
        n = size = fraction = None
    if fraction is not None and (size == 0 or fraction > 1 or (n is not None and size is not None
                                 and abs(fraction * size - n) > Decimal("0.000001"))):
        fraction = None
    percent = None if fraction is None else float((100 * fraction).quantize(Decimal("0.1"), ROUND_HALF_UP))
    group = GROUPS[table]
    if gender:
        group = group.removeprefix("Total ") + " (" + gender.title() + ")"
    return dict(table=table, group=group, people=size, reoffended=n, percent=percent,
                selection=selection, definition=definition, partial=None in (size, n, percent))


def download(url):
    body, _, final = nzfetch.fetch_bytes(url, **OPTIONS)
    # BOCSAR shortens its workbook links without changing the document path.
    canonical = url.replace("/content/dam/dcj/bocsar/documents/", "/documents/", 1)
    if final.partition("#")[0] not in (url, canonical):
        raise ValueError("Unexpected BOCSAR redirect")
    return body


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", help="NSW calendar year of first contact or release, default latest")
    parser.add_argument("--gender", choices=("female", "male"), type=plain, help="published gender subgroup")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = download(URL).decode("utf-8")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        stamp, link, latest = release(page, today)
        if args.year is not None and args.year not in map(str, range(2000, latest + 1)):
            raise InputError(f"Choose a cohort year from 2000 to {latest}")
        year = int(args.year or latest)
        tables = worksheets(download(link))
        results, skipped = [], []
        for table in GROUPS:
            try:
                row = cohort(tables[table], table, latest, year, args.gender)
                if all(row[k] is None for k in ("people", "reoffended", "percent")):
                    raise ValueError("Unreadable cohort")
                results.append(row)
            except (KeyError, ValueError):
                skipped.append(f"Table {table} ({GROUPS[table]})")
        if not results:
            raise ValueError(f"No verifiable cohorts. Skipped {len(skipped)}: {skipped}")
        meta = provenance(URL, OWNER, licence=CREDIT + ". CC BY 4.0 with exceptions.", latest_data=str(latest))
        warning = NOTE + age_warning((today - date.fromisoformat(stamp)).days)
        if skipped:
            warning += f" Skipped {len(skipped)}: {', '.join(skipped)}."
        meta.update(workbook=link, page_updated=stamp, cohort_year=year,
                    database=tables[results[0]["table"]]["A1"], gender=args.gender,
                    warning=warning, total=len(GROUPS), returned=len(results), paging_complete=True,
                    skipped_count=len(skipped), skipped=skipped,
                    partial=bool(skipped) or any(r["partial"] for r in results))
        return result_envelope(results, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError,
            OverflowError, StopIteration, zipfile.BadZipFile, RuntimeError, zlib.error, EOFError) as exc:
        return error_envelope(6, f"Cannot verify NSW reoffending tables: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(CREDIT, meta["workbook"], "page updated", meta["page_updated"], "retrieved", meta["retrieved_at"])
        print(meta["database"], "cohort year", meta["cohort_year"], meta["returned"], "of", meta["total"], "groups.", meta["warning"])
        if meta["partial"]:
            print("Partial results. Missing or inconsistent values appear as unknown.")
        for r in data["results"]:
            n, size, pct = [r[k] if r[k] is not None else "unknown" for k in ("reoffended", "people", "percent")]
            print(r["group"], f"{n} of {size} reoffended within 12 months ({pct}%)", sep=" | ")
        for field in ("selection", "definition"):
            for note in dict.fromkeys(r[field] for r in data["results"]):
                print(note)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
