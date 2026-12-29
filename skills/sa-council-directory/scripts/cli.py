#!/usr/bin/env python3
"""Read SA locality listings or general council contacts from the LGA directory."""
import html
import unicodedata
import argparse
import io
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Local Government Association of South Australia"
HOST = "www.lga.sa.gov.au"
URL = "https://www.lga.sa.gov.au/sa-councils/councils-listing"
NAMES = {"places": "List-of-Councils-by-Suburb-Locality", "contacts": "All-Council-Database"}
TITLES = {"places": "Full list", "contacts": "Sheet1"}
COUNTS = {"places": 1684, "contacts": 69}
HEADERS = dict(zip("IJKLPQST", ("Organisation", "Postal Address", "PostalSuburbAndState", "PostalPostCode",
                                "AreaCode", "BusinessPhone", "WebsiteAddress", "Email")))
INBOXES = set(("admin barossa barunga bbc burnside city cityof council cttg dccp dce dcstreaky dctumby info "
               "kicouncil light localgov mail mitcham office playford plcc pobox1 postbox postmaster records "
               "roxby service townhall walkerville").split())
NOTICE = ("Directory only. A locality can span councils. Entries may combine names or read Out Of Council. "
          "Exact boundaries and service at a particular address are unknown. Contact names can differ. "
          "Only recognised general inboxes are shown.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--locality", help="whole locality or suburb name")
    group.add_argument("--council", help="part of council name for contact search")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    term = args.locality if args.locality is not None else args.council
    if not plain(term):
        p.error("empty search")
    return ("places" if args.locality else "contacts"), plain(term)


def resource(page, kind):
    pattern = (r'href="(https://www\.lga\.sa\.gov\.au/__data/assets/excel_doc/\d+/\d+/' +
               NAMES[kind] + r'-as-at-(\d{1,2}-[A-Za-z]+-\d{4})\.xlsx)"')
    matches = set(re.findall(pattern, page))
    if len(matches) != 1 or "</html>" not in page.lower():
        raise ValueError("directory incomplete or workbook link changed")
    link, date = matches.pop()
    issued = datetime.strptime(date, "%d-%B-%Y").date()
    if issued > datetime.now(ZoneInfo("Australia/Adelaide")).date():
        raise ValueError("future directory date")
    return link, issued.isoformat(), datetime.now(ZoneInfo("Australia/Adelaide")).date() - issued > timedelta(days=366)


def workbook(raw, kind):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sum(x.file_size for x in z.infolist()) > 10_000_000:
            raise ValueError("oversized workbook")
        sheet = ET.fromstring(z.read("xl/workbook.xml")).find(".//{*}sheet")
        links = {x.get("Id"): x.get("Target") for x in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        ref = sheet.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        if sheet.get("name") != TITLES[kind] or links.get(ref) != "worksheets/sheet1.xml":
            raise ValueError("changed directory tab")
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t"))
                   for s in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        xml = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    rows = []
    for index, row in enumerate(xml.findall("{*}sheetData/{*}row"), 1):
        values = {}
        for cell in row.findall("{*}c"):
            key = cell.attrib["r"].rstrip("0123456789")
            if kind == "contacts" and key not in HEADERS:
                continue
            if (key in values or cell.get("r") != f"{key}{index}" or cell.get("t", "n") not in ("s", "n")
                    or cell.find("{*}f") is not None):
                raise ValueError("changed cell format")
            value = cell.findtext("{*}v")
            if cell.get("t") == "s":
                if not value or not value.isdigit():
                    raise ValueError("invalid string reference")
                value = strings[int(value)]
            if value and value.strip():
                values[key] = value.strip()
        rows.append(values)
    if kind == "contacts" and rows.pop(0) != HEADERS:
        raise ValueError("directory columns changed")
    if len(rows) != COUNTS[kind]:
        raise ValueError("directory size changed, check coverage")
    return rows


def contact(row):
    phone = row["Q"]
    if re.fullmatch(r"\d{4} \d{4}", phone) and row.get("P") == "08":
        phone = f"08 {phone}"
    elif not re.fullmatch(r"1300 \d{3} \d{3}", phone):
        raise ValueError("invalid switchboard")
    if not re.fullmatch(r"\d{4}", row["L"]) or not re.fullmatch(r"[\w.-]+", row["S"]):
        raise ValueError("invalid postcode or website")
    emails = []
    for address in row.get("T", "").split(","):
        address = address.strip()
        if address.partition("@")[0].lower() in INBOXES and re.fullmatch(r"\w+@[\w.-]+\.\w+", address):
            emails.append(address)
    return dict(council=row["I"], switchboard=phone, general_emails=emails or None,
                postal_address=" ".join(row[k] for k in "JKL"), website=row["S"])


def select(rows, kind, term):
    if kind == "places":
        if any(set(r) != {"A", "B"} for r in rows) or rows[0]["A"] != "Aberfoyle Park" or rows[-1]["A"] != "Zadows Landing":
            raise ValueError("changed locality list")
        matches = [dict(locality=r["A"], council_entry=r["B"]) for r in rows if plain(r["A"]) == term]
    else:
        contacts = [contact(r) for r in rows]
        if len({r["council"].casefold() for r in contacts}) != len(rows):
            raise ValueError("duplicate contact organisation")
        matches = [r for r in contacts if term in plain(r["council"])]
    if not matches:
        raise InvalidInput("no matching directory entries, check spelling or shorten the council name")
    return matches


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    url = URL
    try:
        kind, term = arguments(argv)
        page = nzfetch.fetch_text(URL, timeout=15, allowed_hosts=[HOST], max_bytes=1_000_000, same_page=True)
        url, issued, old = resource(page, kind)
        time.sleep(20)  # LGA robots.txt crawl delay
        raw, _, _ = nzfetch.fetch_bytes(url, timeout=20, allowed_hosts=[HOST], max_bytes=2_000_000, same_page=True)
        rows = select(workbook(raw, kind), kind, term)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, ArithmeticError,
            IndexError, ET.ParseError, zipfile.BadZipFile, OSError, RuntimeError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid council directory: "}
        message = prefix.get(code, "") + str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    meta = provenance(url, OWNER, licence="CC BY 4.0 with exceptions", latest_data=issued)
    meta.update(directory=URL, total_count=len(rows), source_rows=COUNTS[kind], paging_finished=True, warning=NOTICE)
    if old:
        meta["warning"] += " Directory date is over 366 days old."
    if "--json" in argv:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        print(f"{OWNER} | {url}\nAs at {issued} | retrieved {meta['retrieved_at']} | {len(rows)} matching rows\n{meta['warning']}")
        for row in rows:
            if kind == "places":
                print(row["locality"], row["council_entry"], sep=" | ")
            else:
                print(row["council"], row["switchboard"], ", ".join(row["general_emails"] or ["unknown email"]),
                      row["postal_address"], row["website"], sep=" | ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
