#!/usr/bin/env python3
"""Read NZQA University Entrance literacy standards and published conditions."""
import argparse
from datetime import datetime
import html
import io
import zipfile
import zlib
import xml.etree.ElementTree as ET
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

from nztime import NZ

OWNER = "New Zealand Qualifications Authority"
HOST = "www2.nzqa.govt.nz"
URL = "https://www2.nzqa.govt.nz/ncea/understanding-secondary-quals/university-entrance/literacy-for-ue/"
FILE = "/assets/NCEA/University-entrance/University-Entrance-Literacy-list.xlsx"
BOOK = "https://www2.nzqa.govt.nz" + FILE
HEADER = ["ID", "Subject reference", "Title", "Credits", "Int/Ext", "Reading", "Writing"]
NOTICE = ("Published list only. Check version and year conditions. Credits with two Y flags may be "
          "split between reading and writing. No current status or eligibility determination.")
class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def fold(value):
    text = "".join(c for c in unicodedata.normalize("NFD", value.casefold()) if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", text))


def fetch(url, limit):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=20, max_bytes=limit)
    if final != url:
        raise ValueError("Unexpected NZQA redirect")
    return raw


def listing(page, today):
    stamp, = re.findall(r"This list was last updated on (\d{1,2} [A-Za-z]+ \d{4}):", page)
    day = datetime.strptime(stamp, "%d %B %Y").date()
    if (day > today or page.count(f'href="{FILE}"') != 1 or "</html>" not in page
            or "Y = Yes meets UE requirement" not in page or "N = No does not meet UE requirement" not in page
            or "it is possible to split the credits" not in page):
        raise ValueError("Unexpected literacy list, date or legend")
    return day


def xml(book, name):
    raw = book.read("xl/" + name + ".xml")
    if b"<!DOCTYPE" in raw:
        raise ValueError("Unexpected XML declaration")
    return ET.fromstring(raw)


def unpack(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as book:
        if (len(book.namelist()) != len(set(book.namelist()))
                or sum(f.file_size for f in book.infolist()) > 4000000):
            raise ValueError("Oversized or repeated workbook parts")
        tab, = xml(book, "workbook").findall(".//{*}sheet")
        if tab.get("state", "visible") != "visible":
            raise ValueError("Hidden worksheet")
        strings = ["".join(node.itertext()).strip() for node in xml(book, "sharedStrings")]
        sheet = xml(book, "worksheets/sheet1")
    bounds, = sheet.findall("{*}dimension")
    data, = sheet.findall("{*}sheetData")
    if len(data) < 3 or bounds.get("ref") != "A1:G" + data[-1].get("r"):
        raise ValueError("Incomplete worksheet")
    values = {}
    previous = 0
    for row in data:
        n = int(row.get("r"))
        if n <= previous or row.get("hidden", "0") != "0" or [c.get("r") for c in row] != [k+str(n) for k in "ABCDEFG"]:
            raise ValueError("Missing or repeated worksheet cells")
        previous = n
        values[n] = []
        for c in row:
            if c.find("{*}f") is not None or c.get("t") not in (None, "s"):
                raise ValueError("Unexpected formula or cell type")
            v = c.findtext("{*}v")
            if c.get("t") == "s":
                if not v or not v.isdecimal():
                    raise ValueError("Bad string index")
                v = strings[int(v)]
            values[n].append(v)
    return values


def parse(raw):
    values = unpack(raw)
    heading = " ".join(values.pop(1)[0].split())
    if values.pop(2) != HEADER or not heading.startswith("Standards that contribute to University Entrance literacy requirements from "):
        raise ValueError("Changed literacy list headings")
    start = datetime.strptime(heading.split(" from ")[-1], "%d %B %Y").date()
    rows = []
    for n, (code, ref, title, credits, mode, reading, writing) in values.items():
        if (reading, writing) not in (("Y", "Y"), ("N", "Y"), ("Y", "N")):
            raise ValueError(f"Unknown literacy flags at row {n}")
        if (code, ref, title, credits, mode) != (None, None, "Scholarship if achieved in 2023", None, None):
            if (not re.fullmatch(r"[0-9]{5}", code or "") or not ref or not title
                    or not re.fullmatch("[1-9][0-9]?", credits or "") or mode not in ("IN", "EX")):
                raise ValueError(f"Unrecognised standard at row {n}")
        rows.append(dict(sheet_row=n, standard=code, subject_reference=ref, title=title,
                         credits=int(credits) if credits else None, assessment=mode, reading=reading, writing=writing))
    if not rows or len({r["standard"] for r in rows}) != len(rows):
        raise ValueError("Empty or repeated standards")
    return start, rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--standard", help="Five-digit standard ID")
    parser.add_argument("--query", help="Subject reference or title substring")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.standard is not None and not re.fullmatch("[0-9]{5}", args.standard):
            raise Invalid("Enter a five-digit standard ID")
        term = fold(args.query or "")
        if args.query is not None and not term:
            raise Invalid("Enter a subject or title")
        today = datetime.now(NZ).date()
        updated = listing(fetch(URL, 1200000).decode("utf-8"), today)
        start, rows = parse(fetch(BOOK, 600000))
        if start > today:
            raise ValueError("Future worksheet")
        matches = [r for r in rows if (not args.standard or args.standard == r["standard"])
                   and any(term in fold(r[key] or "") for key in ("subject_reference", "title"))]
        if not matches:
            raise Invalid("No matching published entry. Literacy contribution unknown.")
        note = ("List update over one year old. " if (today - updated).days > 365 else "") + NOTICE
        meta = provenance(URL, OWNER, licence="NZQA copyright. Reference only.", latest_data=updated.isoformat())
        meta.update(workbook_url=BOOK, list_from=start.isoformat(), total=len(rows), returned=len(matches),
                    paging_complete=True, warning=note)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError, zipfile.BadZipFile, RuntimeError, zlib.error, OSError, EOFError) as exc:
        code, message = 6, f"Cannot verify NZQA literacy list: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("{returned} of {total} | list from {list_from} | updated {latest_data} | {workbook_url}".format(**meta))
        print(meta["warning"])
        for r in data["results"]:
            print("Row", r["sheet_row"], r["standard"] or "", r["subject_reference"] or "", r["title"],
                  r["credits"] or "unknown", "credits", r["assessment"] or "mode unknown",
                  "| Reading", r["reading"], "| Writing", r["writing"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
