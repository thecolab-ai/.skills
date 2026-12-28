#!/usr/bin/env python3
"""Find Residential Care records in Australia's 30 June 2026 stocktake."""
import unicodedata
import html
import argparse
from collections import Counter
import io
import json
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.gen-agedcaredata.gov.au"
PAGE = "https://www.gen-agedcaredata.gov.au/resources/access-data/2026/october/list-of-aged-care-homes-and-branches-30-june-2026"
URL = ("https://www.gen-agedcaredata.gov.au/getContentAsset/aea2be93-b648-421c-a113-5e0fe7f690f4/"
       "dfc3d011-8f63-43f6-9ed8-4b444333a1d0/aged-care-homes-and-branches-list-2026-australia.xlsx?language=en-AU")
OWNER = "Department of Health, Disability and Ageing via AIHW GEN"
LICENCE = "© Australian Institute of Health and Welfare, CC BY 4.0 with exclusions. Filtered extract."
TITLE = "AUSTRALIA - List of Aged Care Homes and Branches - Operational, as at 30 June 2026"
NOTE = ("Historical Residential Care payment records. One record can cover multiple sites and names may repeat. "
        "Operational beds on 30 June 2026. Vacancies and present operations unknown.")
HEADER = {"A": "ARCH/Branch name", "B": "Program payment type",
          "C": "ARCH/Branch physical address- line 1", "D": "ARCH/Branch physical address- line 2",
          "E": "ARCH/Branch physical suburb", "F": "ARCH/Branch physical state",
          "G": "ARCH/Branch physical postcode", "V": "2023 LGA name", "W": "Organisation type",
          "X": "Registered Provider name", "Y": "RCH operational beds"}
CORE_HEADER = {k: v for k, v in HEADER.items() if k not in ("V", "W")}
STATES = {"NSW": 823, "VIC": 731, "QLD": 456, "WA": 250, "SA": 234, "TAS": 64, "ACT": 29, "NT": 9}
PROGRAMS = {"Residential Care": 2596, "Service Delivery Branch": 2545, "MPS Program": 183,
            "Transition Care Program": 67, "NATSIFAC Program": 48}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def columns(row, strings):
    fields = {}
    for cell in row.findall("{*}c"):
        ref = re.fullmatch(r"([A-Z]+)([0-9]+)", cell.get("r", ""))
        if not ref:
            return {}
        col, number = ref.groups()
        if col not in HEADER:
            continue
        value = cell.findtext("{*}v", "")
        if (number != row.attrib["r"] or col in fields or cell.find("{*}f") is not None
                or len(cell.findall("{*}v")) > 1):
            fields[col] = None
            continue
        if cell.get("t") == "s" and re.fullmatch("[0-9]{1,8}", value) and int(value) < len(strings):
            value = strings[int(value)]
        elif cell.get("t", "n") != "n":
            fields[col] = None
            continue
        fields[col] = value.strip(" \u200b\r\n")
    return fields


def workbook(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as book:
        if len(book.namelist()) != len(set(book.namelist())) or sum(
                part.file_size for part in book.infolist()) > 85_000_000:
            raise ValueError("Unexpected workbook size or duplicate part")
        sheets = ET.fromstring(book.read("xl/workbook.xml")).findall(".//{*}sheet")
        if [s.get("name") for s in sheets] != ["Notes", "AUS"]:
            raise ValueError("Expected national AUS sheet")
        strings = ["".join(entry.itertext()) for entry in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        with book.open("xl/worksheets/sheet2.xml") as stream:
            # There are over a million empty formatting rows after the records.
            parent = None
            for event, elem in ET.iterparse(stream, events=("start", "end")):
                if event == "start" and elem.tag.endswith("}sheetData"):
                    parent = elem
                if event == "end" and elem.tag.endswith("}row"):
                    if len(elem):
                        yield int(elem.attrib["r"]), columns(elem, strings)
                    parent.clear()


def residential(rows):
    programs, states = Counter(), Counter()
    result, skipped = [], []
    title = False
    header = None
    for index, fields in rows:
        if index == 1:
            title = fields["A"] == TITLE
        elif index == 4:
            header = fields if fields in (HEADER, CORE_HEADER) else None
        elif index > 4:
            if not (title and header) or index != 5 + programs.total():
                raise ValueError("Unverified reporting date, columns or row sequence")
            if header == CORE_HEADER and ("V" in fields or "W" in fields):
                raise ValueError("Area or organisation data without verified headings")
            program = fields.get("B")
            if program and program not in PROGRAMS:
                raise ValueError("Unexpected program for the June 2026 snapshot")
            programs[program] += 1
            if program in PROGRAMS and program != "Residential Care":
                continue
            state = fields.get("F")
            if program == "Residential Care" and state and state not in STATES:
                raise ValueError("Unexpected residential state for the June 2026 snapshot")
            if program == "Residential Care" and state in STATES:
                states[state] += 1
            if (program != "Residential Care" or state not in STATES
                    or not all(fields.get(key) for key in header if key != "D")
                    or fields.get("D", "") is None
                    or not re.fullmatch("[0-9]{4}", fields["G"])
                    or not re.fullmatch("[0-9]{1,9}", fields["Y"])):
                skipped.append(dict(source_row=index, home=fields.get("A") or None))
                continue
            result.append(dict(source_row=index, home=fields["A"], provider=fields["X"],
                               lga=fields.get("V"), organisation_type=fields.get("W"),
                               street=", ".join(filter(None, [fields["C"], fields.get("D")])),
                               suburb=fields["E"], state=fields["F"], postcode=fields["G"],
                               operational_beds=int(fields["Y"])))
    # Unknown program/state cells can only account for missing counts. A known
    # category exceeding its published total still invalidates the snapshot.
    if (programs.total() != sum(PROGRAMS.values())
            or any(programs[k] > n for k, n in PROGRAMS.items())
            or any(states[k] > n for k, n in STATES.items())):
        raise ValueError("Unexpected program or state counts for the June 2026 snapshot")
    return result, skipped


def verify_url(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) !=
               sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the source path or query")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--suburb", help="Exact physical suburb")
    parser.add_argument("--name", help="Part of a home name")
    parser.add_argument("--provider", help="Part of a registered provider name")
    parser.add_argument("--lga", help="Exact 2023 local government area name")
    parser.add_argument("--postcode", help="Four digits, including leading zero")
    parser.add_argument("--state", type=str.upper, choices=STATES)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        terms = [v for v in (args.suburb, args.name, args.postcode, args.provider, args.lga) if v is not None]
        if not terms or not all(plain(v) for v in terms):
            raise Invalid("Specify a suburb, home name, postcode, provider or local government area")
        if args.postcode and not re.fullmatch("[0-9]{4}", args.postcode):
            raise Invalid("Use a four-digit postcode")
        if not 1 <= args.limit <= 200:
            raise Invalid("Limit must be between 1 and 200")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], max_bytes=8_000_000, timeout=20)
        verify_url(URL, final)
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data="2026-06-30")
        records, skipped = residential(workbook(raw))
        missing_details = bool(records and records[0]["lga"] is None)
        if missing_details and args.lga:
            raise ValueError("Cannot filter by local government area without the 2023 LGA column")
        selected = [r for r in records
                    if (not args.suburb or plain(args.suburb) == plain(r["suburb"]))
                    and (not args.postcode or args.postcode == r["postcode"])
                    and (not args.state or args.state == r["state"])
                    and (not args.provider or plain(args.provider) in plain(r["provider"]))
                    and (not args.lga or plain(args.lga) == plain(r["lga"]))
                    and (not args.name or plain(args.name) in plain(r["home"]))]
        kept = selected[:args.limit]
        meta.update(source_page=PAGE, total_residential=PROGRAMS["Residential Care"],
                    matched=len(selected), returned=len(kept), skipped=skipped, skipped_count=len(skipped),
                    paging_complete=True, partial=bool(skipped) or missing_details or len(kept) < len(selected),
                    note=NOTE + (" LGA and organisation type unknown." if missing_details else ""))
        if not selected:
            if skipped:
                raise ValueError("Skipped workbook rows may match the filters")
            raise Invalid("No matching Residential Care record in the 30 June 2026 snapshot")
        return result_envelope(kept, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError,
            zipfile.BadZipFile, RuntimeError, zlib.error, EOFError, OSError) as exc:
        return error_envelope(6, f"Cannot verify aged care workbook: {exc}", meta)


def main(argv):
    answer = run(argv)
    meta = answer["meta"]
    if "--json" in argv:
        print(json.dumps(answer, ensure_ascii=False))
    elif "error" in answer:
        print(answer["error"]["message"], PAGE, file=sys.stderr)
    else:
        print(OWNER, PAGE, "retrieved", meta["retrieved_at"])
        print(LICENCE)
        print(meta["note"])
        print(meta["returned"], "of", meta["matched"], "verified matches")
        for r in answer["results"]:
            print("{home} | {provider} | {operational_beds} operational beds | "
                  "{street}, {suburb} {state} {postcode} | LGA (2023): {lga} | "
                  "{organisation_type} | AUS row {source_row}".format(
                      **{k: v if v is not None else "unknown" for k, v in r.items()}))
    if "--json" not in argv and meta.get("skipped_count"):
        print("PARTIAL. Skipped", meta["skipped_count"], "workbook rows:", file=sys.stderr)
        for item in meta["skipped"]:
            print("AUS row", item["source_row"], item["home"] or "(unnamed)", file=sys.stderr)
    return answer.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
