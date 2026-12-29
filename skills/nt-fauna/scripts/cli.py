#!/usr/bin/env python3
"""Read the Northern Territory Government fauna checklist."""
import unicodedata
import argparse
from datetime import date, datetime, timedelta, timezone
import html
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
import nzfetch

SOURCE = "https://data.nt.gov.au/dataset/nt-fauna-species-checklist"
OWNER = "Northern Territory Government"
GROUPS = ("frogs", "birds", "mammals", "reptiles", "fish", "invertebrates")
HEADERS = ["CLASS", "ORDER", "FAMILY", "GENUS", "SPECIES", "SUBSPECIES", "COMMON NAME",
           "TERRITORY PARKS AND WILDLIFE ACT CLASSIFICATION",
           "ENVIRONMENT PROTECTION AND BIODIVERSITY CONSERVATION ACT CLASSIFICATION", "INTRODUCED STATUS"]
KEYS = ("class", "order", "family", "genus", "species", "subspecies", "common_name",
        "territory_code", "epbc_code", "introduced_status")
NOTE = ("Checklist snapshot. Invertebrates cover threatened taxa only. Blank fields are unknown. "
        "Codes are as published and may differ from current statutory lists.")
PAGE = 50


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


def download():
    body, _, final = nzfetch.fetch_bytes(SOURCE, timeout=12, allowed_hosts=["data.nt.gov.au"], max_bytes=500000)
    if final.partition("#")[0].removesuffix("/") != SOURCE:
        raise ValueError("Redirect changed the source page")
    page = body.decode("utf-8")
    if ("NT Fauna Species Checklist" not in page or "Creative Commons Attribution" not in page
            or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)
            or page.count('class="resource-item"') != 1 or "</html>" not in page):
        raise ValueError("Unexpected dataset page or licence")
    link, = re.findall(r'href="(https://ftp-dlrm\.nt\.gov\.au/main\.html\?[^"]+\.xlsx)"', page)
    url = html.unescape(link)
    raw, _, final = nzfetch.fetch_bytes(url, timeout=15, allowed_hosts=["ftp-dlrm.nt.gov.au"], max_bytes=3000000)
    expected, actual = urlsplit(url), urlsplit(final)
    params = sorted(parse_qsl(expected.query, keep_blank_values=True))
    if (actual.scheme != expected.scheme or actual.netloc.lower() != expected.netloc.lower()
            or actual.path != expected.path or sorted(parse_qsl(actual.query, keep_blank_values=True)) != params):
        raise ValueError("Unexpected download redirect")
    return raw


def cells(row, shared, index):
    values = {}
    if row.get("r") != str(index):
        raise ValueError("Missing or repeated worksheet row")
    for cell in row.findall("{*}c"):
        ref = cell.attrib["r"]
        column = ref[0]
        if ref != column + str(index) or column in values:
            raise ValueError("Invalid cell reference")
        value = cell.findtext("{*}v")
        kind = cell.get("t", "n")
        if kind == "s":
            if not value or not value.isdecimal():
                raise ValueError("Invalid shared string")
            value = shared[int(value)]
        elif kind not in ("str", "n"):
            raise ValueError("Unexpected cell type")
        if value and value.strip():
            values[column] = value.strip()
    return values


def classification(book, shared, skipped):
    """Keep the workbook's full explanations, including regional qualifiers."""
    sheet = ET.fromstring(book.read("xl/worksheets/sheet7.xml"))
    rows = sheet.findall("{*}sheetData/{*}row")
    if cells(rows[0], shared, 1).get("A") != "Classification of Wildlife":
        raise ValueError("Changed classification key")
    key = {}
    for row in rows[1:]:
        number = row.get("r")
        try:
            values = cells(row, shared, int(number))
            if "A" in values:
                code = plain(values["A"])
                if code in key:
                    key[code] = None
                    raise ValueError("Duplicate code")
                key[code] = values["B"]
        except (ValueError, KeyError, TypeError, IndexError):
            skipped.append(f"invalid classification row {number}")
    return key


def parse(raw, today):
    rows, dates, seen, skipped = [], set(), set(), []
    with zipfile.ZipFile(io.BytesIO(raw)) as book:
        if sum(i.file_size for i in book.infolist()) > 12000000 or len(book.namelist()) != len(set(book.namelist())):
            raise ValueError("Oversize or duplicate workbook parts")
        workbook = ET.fromstring(book.read("xl/workbook.xml"))
        names = [s.attrib["name"].lower() for s in workbook.iterfind(".//{*}sheet")]
        props = workbook.find("{*}workbookPr")
        if names != [*GROUPS, "classification"] or (props is not None and props.get("date1904", "0") != "0"):
            raise ValueError("Unexpected worksheets or Excel date system")
        shared = ["".join(s.itertext()) for s in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        try:
            descriptions = classification(book, shared, skipped)
        except (ValueError, KeyError, IndexError, ET.ParseError):
            descriptions = {}
            skipped.append("unreadable classification key, Territory descriptions unavailable")
        for i, group in enumerate(GROUPS, 1):
            sheet = ET.fromstring(book.read(f"xl/worksheets/sheet{i}.xml"))
            data = sheet.find("{*}sheetData")
            table = [cells(r, shared, n) for n, r in enumerate(data[:5], 1)]
            title = "threatened Invertebrate" if group == "invertebrates" else group.title()
            if (table[0]["A"] != f"Checklist of the {title} of Northern Territory"
                    or table[2]["A"] != "This update:" or table[4] != dict(zip("ABCDEFGHIJ", HEADERS))):
                raise ValueError(f"Changed {group} headings")
            dates.add(date(1899, 12, 30) + timedelta(days=int(float(table[2]["B"]))))
            last = max((n for n, row in enumerate(data[5:], 6) if any(len(c) for c in row)), default=5)
            if last == 5:
                skipped.append(f"missing {group} checklist rows")
            expected = 6
            for row in data[5:last]:
                ref = row.get("r", "")
                try:
                    number = int(ref)
                    if number < expected:
                        raise ValueError("Repeated or out-of-order row")
                    values = cells(row, shared, number)
                except (ValueError, KeyError, IndexError):
                    skipped.append(f"invalid {group} row {ref or expected}")
                    if not ref.isdecimal() or ref == str(expected):
                        expected += 1
                    continue
                if number > expected:
                    skipped.append(f"missing {group} rows {expected}–{number-1}")
                expected = number + 1
                if not set("ABCDEHI") <= values.keys() <= set("ABCDEFGHIJ"):
                    skipped.append(f"incomplete {group} row {number}")
                    continue
                key = group, values["E"], values.get("F")
                if key in seen:
                    skipped.append(f"duplicate {group} row {number}")
                    continue
                seen.add(key)
                record = {k: values.get(c) for k, c in zip(KEYS, "ABCDEFGHIJ")}
                rows.append(dict(group=group, sheet_row=number,
                                 territory_description=descriptions.get(plain(values["H"])), **record))
    updated, = dates
    if updated > today:
        raise ValueError("Future checklist update")
    if skipped and not rows:
        raise ValueError("No readable checklist rows")
    return updated.isoformat(), rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="common name, species or subspecies substring")
    parser.add_argument("--group", type=plain, choices=GROUPS)
    parser.add_argument("--code", help="exact Territory classification code")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.page < 1 or (args.name is not None and not plain(args.name)) or (args.code is not None and not plain(args.code)):
            raise Invalid("Supply non-empty filters and a positive page")
        today = datetime.now(timezone.utc).date()
        updated, records, skipped = parse(download(), today)
        codes = sorted({r["territory_code"] for r in records})
        code = plain(args.code)
        if code and code not in {plain(v) for v in codes}:
            if skipped:
                raise ValueError("Cannot verify code on a partial checklist")
            raise Invalid("Unknown Territory code. Choose from " + ", ".join(codes))
        term = plain(args.name)
        matches = [r for r in records if (not args.group or args.group == r["group"])
                   and (not code or code == plain(r["territory_code"]))
                   and any(term in plain(r[k] or "") for k in ("common_name", "species", "subspecies"))]
        offset = PAGE * (args.page - 1)
        selected = matches[offset:offset + PAGE]
        if not selected and skipped:
            raise ValueError("Cannot verify absence on a partial checklist")
        if not selected:
            raise Invalid("No matching checklist rows on this page. Check spelling, filters and page.")
        more = offset + len(selected) < len(matches)
        meta = provenance(SOURCE, OWNER, licence="Creative Commons Attribution", latest_data=updated)
        meta.update(total=len(matches), returned=len(selected), listed=len(records), page=args.page,
                    next_page=args.page + 1 if more else None, paging_complete=not more,
                    complete=not skipped and len(selected) == len(matches), notice=NOTE,
                    skipped=skipped, skipped_count=len(skipped))
        if skipped:
            meta["notice"] = f"Checklist omissions ({len(skipped)}): {', '.join(skipped)}. " + meta["notice"]
        if (today - date.fromisoformat(updated)).days > 730:
            meta["notice"] = "Checklist update over 730 days old. " + meta["notice"]
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(SOURCE, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(SOURCE, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, RuntimeError,
            ET.ParseError, zipfile.BadZipFile, zlib.error, EOFError, OSError) as exc:
        return error_envelope(6, f"Cannot verify NT fauna workbook: {exc}", provenance(SOURCE, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, SOURCE, "updated", m["latest_data"], "retrieved", m["retrieved_at"], m["licence"])
        print(m["notice"])
        print("Page", m["page"], "|", m["returned"], "of", m["total"], "| next", m["next_page"] or "none")
        for r in data["results"]:
            print(r["group"], r["common_name"] or "unknown", r["subspecies"] or r["species"],
                  "Territory " + r["territory_code"], "EPBC " + r["epbc_code"],
                  r["introduced_status"] or "unknown", sep=" | ")
        for code, description in dict.fromkeys((r["territory_code"], r["territory_description"])
                                                for r in data["results"]):
            if description:
                print("Territory", code, "|", description)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
