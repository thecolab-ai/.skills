#!/usr/bin/env python3
"""Find provider registration and regulatory notices by name or ABN."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, date, timedelta
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.agedcarequality.gov.au"
URL = "https://www.agedcarequality.gov.au/sites/default/files/media/acqsc-provider-register.xlsx"
OWNER = "Aged Care Quality and Safety Commission"
TERMS = "Personal or internal use only under default terms. No commercial use or redistribution."
SCOPE = ("Snapshot only. Missing fields are unknown. No listed notice does not establish compliance. "
         "Retain the initiator and reason for any revocation or suspension.")
SHEETS = {1: "Index", 2: "Provider Details", 6: "Regulatory Notices"}
PROVIDER = {
    "A": "Entity Name", "B": "Business Name", "C": "ABN", "D": "Registration Start Date",
    "E": "Registration End Date", "F": "Registration Lapse Date", "G": "Registration Status",
    "I": "Suburb", "J": "State", "K": "Postcode",
    "O": "Suspension Initiated By", "P": "Suspension Start Date", "Q": "Suspension End Date",
    "R": "Suspension Reason", "S": "Revocation Date", "T": "Revocation Initiated By",
    "U": "Revocation Reason", "V": "Provider Banning Order Date", "W": "Banning Order Register Link"}
NOTICE = {
    "A": "Entity Name", "B": "Business Name", "C": "ABN", "D": "Regulatory Notice Start Date",
    "E": "Regulatory Notice End Date", "F": "Link to Regulatory Notice Detail",
    "G": "Regulatory Notice Issued By", "H": "Regulatory Notice Status", "I": "Regulatory Notice Type",
    "J": "Regulatory Notice Detail", "K": "Regulatory Notice: Action Provider Must Take or Refrain From Taking"}


def age_warning(days):
    return " This register is over 7 days old. Check for updates." if days > 7 else ""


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


def search_key(query):
    if query is None:
        return None
    term = plain(query)
    digits = re.fullmatch(r"(?:abn *:? *)?([0-9 ]+)", term)
    if digits:
        abn = digits[1].replace(" ", "")
        if len(abn) == 11:
            return abn
        # Spaced digits can be part of a name, e.g. a published company number.
        # Keep prefixed and dashed inputs on the strict ABN path.
        if " " in term and re.fullmatch(r"[0-9\s]+", query):
            return term
        raise Invalid("Enter all 11 digits of the ABN")
    term = term.replace(".", "").strip()
    if not term:
        raise Invalid("Enter a provider name or 11-digit ABN")
    return term


def sheet(xml, strings, *, table=False):
    rows = {}
    for parent in xml.findall(".//{*}row"):
        number = int(parent.attrib["r"])
        cells = {}
        for c in parent.findall("{*}c"):
            try:
                if c.find("{*}f") is not None:
                    raise ValueError("Unexpected formula in published table")
                v = c.findtext("{*}v")
                if v is None and c.get("t", "n") == "n":
                    continue
                ref = re.fullmatch(r"([A-Z]+)([0-9]+)", c.get("r", ""))
                if not ref or ref[2] != parent.get("r"):
                    raise ValueError("Cell reference disagrees with register row")
                col = ref[1]
                if v is None or col in cells or c.get("t", "n") not in ("s", "n"):
                    raise ValueError("Invalid workbook cell")
                if c.get("t") == "s":
                    if not v.isdecimal() or int(v) >= len(strings):
                        raise ValueError("Invalid string reference")
                    v = strings[int(v)]
                cells[col] = v.strip()
            except ValueError as exc:
                if not table or number == 1:
                    raise
                cells["_error"] = str(exc)
        if number in rows:
            raise ValueError("Repeated register row")
        if cells:
            rows[number] = cells
    return rows


def workbook(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        def xml(path):
            if z.getinfo(path).file_size > 6_000_000:
                raise ValueError("Oversized workbook part")
            return ET.fromstring(z.read(path))

        if len(set(z.namelist())) != len(z.namelist()):
            raise ValueError("Repeated workbook part")
        book = xml("xl/workbook.xml")
        if any(node.get("date1904", "0") not in ("0", "false") for node in book.findall("{*}workbookPr")):
            raise ValueError("Unexpected workbook epoch")
        names = book.findall(".//{*}sheet")
        if any(names[i-1].get("name", "").strip() != name for i, name in SHEETS.items()):
            raise ValueError("Workbook tabs changed")
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t"))
                   for s in xml("xl/sharedStrings.xml")]
        return {i: sheet(xml(f"xl/worksheets/sheet{i}.xml"), strings, table=i != 1) for i in SHEETS}


def record(row, headers):
    if "_error" in row:
        raise ValueError(row["_error"])
    if not re.fullmatch(r"[0-9]{11}", row.get("C") or "") or not row.get("A"):
        raise ValueError("Invalid provider identifier")
    result = {}
    for col, field in headers.items():
        value = row.get(col) or None
        if value and field.endswith(" Date"):
            if not value.isdecimal() or not 30000 <= int(value) <= 90000:
                raise ValueError("Unexpected date serial")
            value = (date(1899, 12, 30) + timedelta(days=int(value))).isoformat()
        if field == "Postcode" and value and re.fullmatch(r"[0-9]{3}", value):
            value = value.zfill(4)
        result[field] = value
    return result


def records(sheet_rows, headers, *, allow_header_only=False, skipped=None, providers=None):
    if (any(sheet_rows[1].get(k) != h for k, h in headers.items())
            or set(sheet_rows) != set(range(1, len(sheet_rows) + 1))):
        raise ValueError("Missing or changed register table")
    if len(sheet_rows) == 1 and not allow_header_only:
        raise ValueError("Register table contains only headings")
    abns = Counter(row.get("C") for row in sheet_rows.values())
    for number in range(2, len(sheet_rows) + 1):
        row = sheet_rows[number]
        try:
            result = record(row, headers)
            if headers == PROVIDER:
                if abns[result["ABN"]] > 1 or not result["Registration Status"]:
                    raise ValueError("Duplicate ABN or missing status")
            elif providers is not None:
                provider = providers.get(result["ABN"])
                if (not provider or provider["Entity Name"] != result["Entity Name"]
                        or not result["Regulatory Notice Type"] or not result["Regulatory Notice Start Date"]
                        or not result["Regulatory Notice Detail"]):
                    raise ValueError("Mismatched or incomplete notice")
        except ValueError as exc:
            if skipped is None:
                raise
            skipped.append(dict(sheet=SHEETS[2 if providers is None else 6], row=number,
                                name=row.get("A") or row.get("B"), abn=row.get("C"), reason=str(exc)))
            continue
        yield result


def lookup(tabs, today, query, *, skipped=None):
    skipped = [] if skipped is None else skipped
    query = search_key(query)
    cover = tabs[1]
    if cover[7]["A"] != "Provider Register" or cover[9]["A"] != "Data compiled date:":
        raise ValueError("Unknown register")
    stamp = cover[9]["C"]
    day = datetime.strptime(stamp, "%d/%m/%y as at %I:%M %p").date()
    if day > today:
        raise ValueError("Future or more than seven days old")
    providers = {}
    for provider in records(tabs[2], PROVIDER, skipped=skipped):
        provider["notices"] = []
        providers[provider["ABN"]] = provider
    # Only attach notices to an unambiguous ABN and matching published entity.
    for notice in records(tabs[6], NOTICE, allow_header_only=query is not None,
                          skipped=skipped, providers=providers):
        providers[notice["ABN"]]["notices"].append(notice)
    rows = []
    for provider in providers.values():
        if query is None:
            match = bool(provider["notices"])
        elif query.isdecimal():
            match = query == provider["ABN"]
        else:
            match = any(query in plain(provider[k]).replace(".", "")
                        for k in ("Entity Name", "Business Name"))
        if match:
            rows.append(provider)
    if not rows and skipped:
        raise ValueError("Unreadable records may affect the match")
    if not rows and query is not None:
        raise Invalid("No matching provider in this register snapshot")
    scope = SCOPE
    if skipped:
        scope += " Some rows were skipped. Provider and notice results may be incomplete."
    if len(tabs[6]) == 1:
        scope += " Regulatory notices unknown. Only headings are present on the notices sheet."
    return rows, dict(latest_data=day.isoformat(), compiled=stamp, time_zone="Not stated",
                      provider_rows=len(tabs[2])-1, notice_rows=len(tabs[6])-1, returned=len(rows),
                      skipped=skipped, skipped_count=len(skipped),
                      paging_complete=True, partial=True, scope=scope + age_warning((today - day).days))


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("query", nargs="?", type=str.strip, help="Name fragment or exact 11-digit ABN")
    group.add_argument("--notices", action="store_true", help="Only providers on Regulatory Notices tab")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=TERMS)
    skipped = []
    try:
        args = parser.parse_args(argv)
        search_key(args.query)  # Reject invalid input before downloading the register.
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=30, max_bytes=6_000_000)
        if final != URL:
            raise ValueError("Unexpected register redirect")
        rows, info = lookup(workbook(raw), datetime.now(ZoneInfo("Australia/Sydney")).date(), args.query,
                            skipped=skipped)
        meta.update(info)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError,
            zipfile.BadZipFile, RuntimeError, EOFError, zlib.error, ArithmeticError):
        if skipped:
            meta.update(partial=True, skipped=skipped, skipped_count=len(skipped))
        return error_envelope(6, "Register stale, unreadable or changed. Provider information unknown.", meta)


def main(argv):
    result = run(argv)
    m = result["meta"]
    if "--json" not in argv and m.get("skipped"):
        print("Partial, skipped", m["skipped_count"], *m["skipped"], file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], URL, file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(TERMS, m["scope"])
        print("Compiled", m["compiled"], "(zone unknown)", m["provider_rows"], "providers,",
              m["notice_rows"], "notice rows.", m["returned"], "matched providers:")
        for row in result["results"]:
            print(" | ".join(f"{k}={v}" for k, v in row.items() if v and k != "notices"))
            if m["notice_rows"] and not m["skipped"]:
                print(len(row["notices"]), "notices listed in this snapshot")
            for notice in row["notices"]:
                print(" | ".join(f"{k}={v or 'unknown'}" for k, v in notice.items()))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
