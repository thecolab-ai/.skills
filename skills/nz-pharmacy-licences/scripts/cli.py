#!/usr/bin/env python3
"""Find New Zealand pharmacy operators and premises in Medsafe's monthly extract."""
import html
import unicodedata
import argparse
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "medsafe.govt.nz"
ROOT = f"https://{HOST}/compliance/"
PAGE = ROOT + "pharmacy-licence-register.asp"
FILE = ROOT + "PharmacyLicenceRegister.xlsx"
LICENCE = "Crown copyright. Credit Medsafe. Commercial use requires written permission."
COLUMNS = ["LEGAL_ENTITY_NAME", "PREMISES_NAME", "STREET_ADDRESS", "HEALTHNZ_DISTRICT", "HEALTHNZ_REGION"]
FIELDS = ["operator", "premises", "address", "district", "region"]
NOTE = ("Monthly extract only. Register date is from the landing page. Workbook modification is a file "
        "timestamp. Exact snapshot date and current licences unknown. Districts and regions as listed.")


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


def require(ok):
    if not ok:
        raise ValueError("Unexpected register format")


def publication(doc, today):
    require("<h2>Pharmacy Licence Register" in doc and "</html>" in doc)
    link, = re.findall(r'<a href="([^"]+)">Pharmacy Licence Register</a>', doc)
    require(link == "PharmacyLicenceRegister.xlsx")
    stamp, = re.findall(r"Register updated:\s*(\d{1,2} \w+ \d{4})\s*</em>", doc)
    when = datetime.strptime(stamp, "%d %B %Y").date()
    require(when <= today)
    return when


def xml(book, name):
    require(book.getinfo(name).file_size <= 8_000_000)
    return ET.fromstring(book.read(name))


def read_cells(row, i, strings):
    cells = row.findall("{*}c")
    require(len(cells) in (4, 5))
    values = []
    for column, cell in zip("ABCDE", cells):
        require(cell.get("r") == column + str(i) and cell.find("{*}f") is None)
        require(len(cell.findall("{*}v")) <= 1)
        raw = cell.findtext("{*}v")
        if raw is None and column == "E" and cell.get("t") is None:
            values.append(None)
        else:
            require(cell.get("t") == "s" and raw and raw.isdecimal() and int(raw) < len(strings))
            value = strings[int(raw)]
            require((value or column == "E") and "\ufffd" not in value)
            values.append(value or None)
    return values


def extract(data):
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        require(len(book.namelist()) == len(set(book.namelist())))
        sheet, = xml(book, "xl/workbook.xml").findall(".//{*}sheet")
        require(sheet.get("state", "visible") == "visible")
        stamp = xml(book, "docProps/core.xml").findtext("{*}modified")
        require(stamp and stamp.endswith("Z"))
        modified = datetime.fromisoformat(stamp[:-1] + "+00:00")
        require(modified.tzinfo is not None and modified <= datetime.now(timezone.utc))
        table = xml(book, "xl/tables/table1.xml")
        require([c.get("name") for c in table.findall(".//{*}tableColumn")] == COLUMNS)
        strings = ["".join(t.text or "" for t in entry.iterfind(".//{*}t")).strip()
                   for entry in xml(book, "xl/sharedStrings.xml").findall("{*}si")]
        sheet_data = xml(book, "xl/worksheets/sheet1.xml")
    rows = sheet_data.findall("{*}sheetData/{*}row")
    dimension = sheet_data.find("{*}dimension")
    require(len(rows) >= 1 and dimension is not None
            and dimension.get("ref") == table.get("ref") == f"A1:E{len(rows)}")
    records, skipped = [], []
    for i, row in enumerate(rows, 1):
        require(row.get("r") == str(i) and row.get("hidden", "0") == "0")
        try:
            values = read_cells(row, i, strings)
        except ValueError:
            if i == 1:
                raise
            skipped.append(f"row {i}")
            continue
        if i == 1:
            require(values == COLUMNS)
        else:
            if len(values) == 4:
                values.append(None)
            records.append(dict(row=i, **dict(zip(FIELDS, values))))
    return records, stamp, skipped


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    for field in FIELDS:
        parser.add_argument("--" + field, help=f"Case-insensitive substring in {field}")
    parser.add_argument("--limit", type=int, default=25, help="Show the first 1 to 100 matches")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        filters = {k: plain(v) for k, v in vars(args).items() if k in FIELDS and v is not None}
        if not filters or not all(filters.values()) or not 1 <= args.limit <= 100:
            raise Invalid("Supply a nonblank premises, operator, address, district or region filter and use a limit of 1 to 100.")
        opts = dict(allowed_hosts={HOST}, timeout=15)
        raw, _, final = nzfetch.fetch_bytes(PAGE, max_bytes=300_000, **opts)
        if final.partition("#")[0].removesuffix("/") != PAGE.removesuffix("/"):
            raise ValueError("Unexpected register page redirect")
        doc = raw.decode("utf-8", "replace")
        today = datetime.now(NZ).date()
        when = publication(doc, today)
        data, _, final_url = nzfetch.fetch_bytes(FILE, max_bytes=1_000_000, **opts)
        require(final_url == FILE)
        rows, stamp, skipped = extract(data)
        matches = [r for r in rows if all(v in plain(r[k]) for k, v in filters.items())]
        results = matches[:args.limit]
        meta = provenance(PAGE, "Medsafe", licence=LICENCE, latest_data=when.isoformat())
        age = (today - when).days
        note = NOTE
        if age > 31:
            note += " The stated register date is over 31 days old. Treat as historical."
        meta.update(workbook_url=FILE, workbook_modified=stamp, register_age_days=age, over_31_days=age > 31,
                    rows_checked=len(rows) + len(skipped), skipped=skipped, skipped_count=len(skipped),
                    total=len(matches), returned=len(results),
                    partial=bool(skipped) or len(matches) > len(results), paging_complete=True, note=note)
        if skipped:
            meta["note"] += f" Skipped {len(skipped)} unreadable records: " + ", ".join(skipped)
            if not results:
                return error_envelope(6, "Cannot verify a match. " + meta["note"], meta)
        if not rows:
            meta["note"] += " No pharmacies listed. Current licence status unknown."
        elif not results:
            return error_envelope(2, "No match in this extract. Current licence status unknown.", meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(PAGE, "Medsafe"))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(PAGE, "Medsafe"), retry_after=exc.retry_after)
    except (ValueError, KeyError, ET.ParseError, zipfile.BadZipFile, zlib.error, RuntimeError, EOFError):
        return error_envelope(6, "Unverified Medsafe register date, file or worksheet structure.",
                              provenance(PAGE, "Medsafe"))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    out = run(argv)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        m = out["meta"]
        print("Medsafe", PAGE, "register updated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(FILE, "modified", m["workbook_modified"])
        print(m["note"])
        print(m["returned"], "of", m["total"], "matches in", m["rows_checked"], "rows")
        for r in out["results"]:
            print("Row", r["row"], r["premises"], "| operator", r["operator"], "|", r["address"],
                  "| district", r["district"], "| region", r["region"] or "unknown")
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
