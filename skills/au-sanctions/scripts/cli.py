#!/usr/bin/env python3
"""Read matching name rows from DFAT's Australian sanctions Consolidated List."""
import html
import unicodedata
import argparse
from datetime import date, datetime, timedelta, timezone
import io
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://www.dfat.gov.au/sites/default/files/Australian_Sanctions_Consolidated_List.xlsx"
OWNER = "Department of Foreign Affairs and Trade website – www.dfat.gov.au"
LICENCE = "CC BY 4.0 International with exceptions"
# The same download URL can return older copies even after DFAT publishes a replacement.
VERIFIED_RELEASE = datetime(2026, 12, 23, 23, 15, 27, tzinfo=timezone.utc)
NOTE = ("DFAT name rows only. A matching name does not establish identity. A missing match gives no clearance. "
        "Check the source listing and associated names. Measures can differ by row. "
        "A newer workbook may exist. Current status unknown.")
HEADERS = ["Reference", "Name of Individual or Entity", "Type", "Name Type", "Alias Strength",
           "Date of Birth", "Place of Birth", "Citizenship", "Address", "Additional Information",
           "Listing Information", "IMO Number", "Committees", "Control Date", "Instrument of Designation",
           "Targeted Financial Sanction", "Travel Ban", "Arms Embargo", "Maritime Restriction"]
COLUMNS = "ABCDEFGHIJKLMNOPQRS"
FLAGS = ["targeted_financial_sanction", "travel_ban", "arms_embargo", "maritime_restriction"]


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--name", help="Case-insensitive name fragment including aliases")
    group.add_argument("--reference", help="Exact row reference, including suffix if applicable")
    group.add_argument("--imo", help="Seven digits, optionally prefixed by IMO")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 25 or args.offset < 0:
        raise InvalidInput("Use limit 1–25 and non-negative offset")
    if args.reference is not None:
        args.reference = args.reference.lower()
        if not re.fullmatch("[0-9]+[a-z]*", args.reference):
            raise InvalidInput("Use a reference number with optional letter suffix")
    elif args.imo is not None:
        number = re.fullmatch(r"(?:IMO(?:\s*[-\u2010-\u2015\u2212])?\s*)?([0-9]{7})",
                              args.imo.strip().upper())
        if not number:
            raise InvalidInput("Use seven IMO digits with optional IMO prefix")
        args.imo = number[1]
    else:
        args.name = plain(args.name)
        if not 1 <= len(args.name) <= 200 or not any(c.isalnum() for c in args.name):
            raise InvalidInput("Use a name fragment with at least one letter or number")
    return args


def cells(row, n, strings, fields):
    for cell in row.findall("{*}c"):
        ref = cell.attrib["r"]
        col = ref[0]
        if col not in COLUMNS or ref[1:] != str(n) or col in fields:
            raise ValueError("unexpected or repeated cell")
        if n > 1 and col not in "ABCDEKLMNOPQRS":
            continue
        if cell.find("{*}f") is not None:
            raise ValueError("unexpected formula")
        value = cell.findtext("{*}v")
        kind = cell.get("t", "n")
        if n > 1 and col in "PQRS":
            if kind != "b" or value not in ("0", "1"):
                raise ValueError("missing or changed measure")
            fields[col] = value == "1"
            continue
        if kind == "s" and value and value.isdigit():
            value = strings[int(value)]
        elif kind != "n":
            raise ValueError("unexpected data type")
        fields[col] = " ".join(value.split()) if value else None


def record(fields, n, modified):
    ref = fields["A"]
    match = re.fullmatch(r"([0-9]+)([a-z]*)", ref)
    kind, role, strength = fields["C"], fields["D"], fields.get("E")
    if (not match or not fields["B"] or not fields["M"] or kind not in ("Entity", "Vessel", "Individual")
            or role not in ("Primary Name", "Alias", "Original Script")
            or bool(match[2]) != (role != "Primary Name")
            or strength not in (("Strong", "Weak") if role == "Alias" else (None,))):
        raise ValueError(f"unverified name fields on row {n}")
    imo = fields.get("L")
    if imo is not None and (kind != "Vessel" or not re.fullmatch("[0-9]{7}", imo)):
        raise ValueError("unexpected vessel number")
    control = date(1899, 12, 30) + timedelta(days=int(fields["N"]))
    if not date(1900, 3, 1) <= control <= modified + timedelta(days=1):
        raise ValueError("unexpected control date")
    return dict(row=n, reference=ref, primary_reference=match[1], name=fields["B"], type=kind,
                name_type=role, alias_strength=strength, imo=imo, committees=fields["M"],
                listing_information=fields.get("K"), instrument_of_designation=fields.get("O"),
                control_date=control.isoformat(), measures={k: fields[c] for k, c in zip(FLAGS, "PQRS")})


def read_book(body, now, skipped):
    seen = set()
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        if (len(book.namelist()) != len(set(book.namelist()))
                or sum(f.file_size for f in book.infolist()) > 60_000_000):
            raise ValueError("repeated or oversized workbook parts")
        workbook = ET.fromstring(book.read("xl/workbook.xml"))
        if (len(workbook.findall("./{*}sheets/{*}sheet")) != 1
                or any(p.get("date1904", "0") not in ("0", "false") for p in workbook.findall("{*}workbookPr"))):
            raise ValueError("changed workbook structure or date system")
        stamp = ET.fromstring(book.read("docProps/core.xml")).find("{*}modified").text
        modified = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if modified < VERIFIED_RELEASE:
            raise ValueError(f"superseded workbook {stamp}, DFAT published a newer version")
        if now < modified:
            raise ValueError("future workbook modification date")
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t"))
                   for s in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        rows = {}
        dimension = None
        with book.open("xl/worksheets/sheet1.xml") as source:
            n = 0
            for _, element in ET.iterparse(source):
                tag = element.tag.split("}")[-1]
                if tag == "dimension":
                    dimension = element.get("ref")
                if tag != "row":
                    continue
                n += 1
                if element.get("r") != str(n):
                    raise ValueError("unexpected row sequence")
                fields = {}
                if n == 1:
                    cells(element, n, strings, fields)
                    if [fields[c] for c in COLUMNS] != HEADERS:
                        raise ValueError("changed Consolidated List headers")
                    continue
                try:
                    cells(element, n, strings, fields)
                    row = record(fields, n, modified.date())
                except (ValueError, KeyError, TypeError, IndexError, OverflowError):
                    row = None
                finally:
                    element.clear()
                # Even an otherwise damaged row can make a reference ambiguous.
                ref = fields.get("A") or ""
                if not re.fullmatch(r"[0-9]+[a-z]*", ref):
                    skipped.append(f"row {n} (unknown reference, invalid fields)")
                    continue
                if ref in seen:
                    if ref in rows:
                        skipped.append(f"row {rows.pop(ref)['row']} (duplicate {ref})")
                    skipped.append(f"row {n} (duplicate {ref})")
                    continue
                seen.add(ref)
                if row is None:
                    skipped.append(f"row {n} ({ref}, invalid fields)")
                    continue
                rows[ref] = row
        if not rows or dimension != f"A1:S{n}":
            raise ValueError("empty or incomplete worksheet")
    differences = set()
    verified = []
    for r in rows.values():
        primary = rows.get(r["primary_reference"])
        if not primary or primary["type"] != r["type"]:
            skipped.append(f"row {r['row']} ({r['reference']} has no verified primary)")
            continue
        if primary["measures"] != r["measures"]:
            differences.add(r["primary_reference"])
        r["primary_name"] = primary["name"]
        verified.append(r)
    if not verified:
        raise ValueError("no verifiable primary references")
    for r in verified:
        # A dropped row may belong to any listing. Only observed differences are certain.
        varies = r["primary_reference"] in differences
        r["measures_vary_within_listing"] = varies if varies or not skipped else None
    return stamp, verified


def run(argv, now=None):
    try:
        args = arguments(argv)
        data, _, final = nzfetch.fetch_bytes(URL, timeout=30, allowed_hosts={"www.dfat.gov.au"}, max_bytes=5000000)
        expected, actual = urlsplit(URL), urlsplit(final)
        if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.query
                or actual.path.removesuffix("/") != expected.path.removesuffix("/")):
            raise ValueError("Unexpected redirect away from the requested source")
        now = now or datetime.now(timezone.utc)
        skipped = []
        stamp, rows = read_book(data, now, skipped)
        warning = NOTE
        if now - datetime.fromisoformat(stamp.replace("Z", "+00:00")) > timedelta(days=31):
            warning = "Workbook over 31 days old. Check DFAT for a newer release. " + warning
        if args.name:
            hits = [r for r in rows if args.name in plain(r["name"])]
        elif args.imo:
            hits = [r for r in rows if args.imo == r["imo"]]
        else:
            hits = [r for r in rows if args.reference == r["reference"]]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(date_basis="workbook modification UTC", source_rows=len(rows) + len(skipped), total=len(hits),
                    offset=args.offset, warning=warning)
        if skipped:
            detail = f"Skipped {len(skipped)} unverifiable rows. " + ", ".join(skipped)
            meta.update(skipped=len(skipped), skipped_rows=skipped, partial=True, warning=warning + " " + detail)
            if args.offset >= len(hits):
                return error_envelope(6, "Cannot verify a match. " + detail, meta)
        if args.offset >= len(hits):
            return error_envelope(2, "No matching name row at this offset. Sanctions status unknown.", meta)
        page = hits[args.offset:args.offset + args.limit]
        end = args.offset + len(page)
        meta.update(returned=len(page), partial=bool(skipped) or len(page) < len(hits),
                    paging_finished=end == len(hits),
                    next_offset=end if end < len(hits) else None)
        return result_envelope(page, meta)
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, RuntimeError,
            ET.ParseError, zipfile.BadZipFile, zlib.error, EOFError) as exc:
        code, message = 6, f"Cannot verify DFAT workbook. {exc}"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, LICENCE)
        print(URL, "modified", meta["latest_data"], "retrieved", meta["retrieved_at"])
        print(meta["returned"], "of", meta["total"], "name rows · offset", meta["offset"],
              "· next", meta["next_offset"] if meta["next_offset"] is not None else "none")
        print(meta["warning"])
        for row in data["results"]:
            print(" | ".join(f"{key}={value if value is not None else 'unknown'}" for key, value in row.items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
