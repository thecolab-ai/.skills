#!/usr/bin/env python3
"""Read Victoria's private hospital or day procedure centre contact list."""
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
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.health.vic.gov.au"
BASE = f"https://{HOST}/private-health-service-establishments/"
OWNER = "Victorian Department of Health"
CREDIT = "© State of Victoria. Restricted reuse. https://www.health.vic.gov.au/copyright"
NOTE = ("Published contacts only. Current details and registration unknown. Suburb spellings "
        "can vary in the source. Try a postcode or part of the name.")
LISTS = {
    "hospitals": ("private-hospitals", "Private Hospitals list",
                  ["Facility Name", "Fac Add", "Fac Add SUB", "Pcode", "Telephone"]),
    "centres": ("day-procedure-centres", "DPC contact list",
                ["Facility Name", "Address", "Suburb", "Pcode", "Telephone"]),
}
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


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


def require(ok, message):
    if not ok:
        raise ValueError(message)


def discover(page, slug):
    label = slug.replace("-", " ")
    links = re.findall(r'aria-label="Contact details for ' + label +
                       r' File type: Excel\.[^"]*" href="([^"]+)"', page)
    require("</html>" in page and len(links) == 1 and re.fullmatch(
        r"/sites/default/files/20\d\d-\d\d/[A-Za-z0-9_-]+\.xlsx", links[0]),
        "Cannot identify one current contact workbook")
    return f"https://{HOST}" + links[0]


def contacts(blob, kind, now):
    _, title, header = LISTS[kind]
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        def xml(path):
            require(archive.getinfo(path).file_size <= 2_000_000, "Oversized worksheet")
            raw = archive.read(path)
            require(b"<!DOCTYPE" not in raw and b"<!ENTITY" not in raw and b"\x00" not in raw, "Unexpected XML")
            return ET.fromstring(raw)

        stamp = xml("docProps/core.xml").findtext("{*}modified")
        require(stamp and stamp.endswith("Z"), "Missing workbook modification time")
        modified = datetime.fromisoformat(stamp[:-1] + "+00:00")
        require(modified <= now + timedelta(minutes=5),
                f"Workbook modification time in future ({stamp})")
        sheet, = xml("xl/workbook.xml").findall(f"{NS}sheets/{NS}sheet")
        require(sheet.get("name") == title and sheet.get("state", "visible") == "visible", "Unexpected tab")
        rel, = [v for k, v in sheet.attrib.items() if k.endswith("}id")]
        targets = [e.get("Target") for e in xml("xl/_rels/workbook.xml.rels") if e.get("Id") == rel]
        require(targets == ["worksheets/sheet1.xml"], "Unexpected worksheet reference")
        strings = ["".join(t.text or "" for t in s.iter(NS + "t"))
                   for s in xml("xl/sharedStrings.xml").findall(NS + "si")]
        tab = xml("xl/worksheets/sheet1.xml")
        records = tab.findall(f"{NS}sheetData/{NS}row")
        require(records and tab.find(NS + "dimension").get("ref") == f"A1:E{len(records)}",
                "Incomplete workbook range")
        result = []
        for n, row in enumerate(records, 1):
            require(row.get("r") == str(n) and row.get("hidden", "0") == "0", "Hidden or missing row")
            values = []
            cells = row.findall(NS + "c")
            require(len(cells) == 5, "Expected five contact columns")
            for letter, cell in zip("ABCDE", cells):
                require(cell.get("r") == f"{letter}{n}" and cell.find(NS + "f") is None, "Unexpected cell")
                v = cell.findtext(NS + "v")
                require(v and v.isdecimal(), "Missing or malformed cell value")
                if cell.get("t") == "s":
                    v = strings[int(v)]
                else:
                    require(letter == "D" and cell.get("t", "n") == "n", "Unexpected contact format")
                require(v.strip(), "Empty contact field")
                values.append(" ".join(v.split()))
            if n == 1:
                require(values == header, "Changed contact headings")
                continue
            name, address, suburb, postcode, telephone = values
            require(re.fullmatch(r"[0-9]{4}", postcode) and re.fullmatch(
                r"[0-9 ()-]+", telephone) and len(re.sub(r"\D", "", telephone)) == 10,
                f"Unexpected postcode or telephone at row {n}")
            result.append(dict(name=name, address=address, suburb=suburb, postcode=postcode,
                               telephone=telephone, row=n))
        return result, stamp


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("directory", choices=LISTS)
    parser.add_argument("--name", help="part of facility name")
    parser.add_argument("--suburb", help="exact suburb as printed")
    parser.add_argument("--postcode", help="four digits")
    parser.add_argument("--json", action="store_true")
    url = BASE + LISTS["hospitals"][0]

    def source():
        return provenance(url, OWNER, licence=CREDIT)

    try:
        args = parser.parse_args(argv)
        slug = LISTS[args.directory][0]
        url = BASE + slug
        if any(s is not None and not plain(s) for s in (args.name, args.suburb)):
            raise Invalid("Specify a non-blank name or suburb")
        if args.postcode is not None and not re.fullmatch(r"[0-9]{4}", args.postcode):
            raise Invalid("Use a four digit postcode")
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=2_000_000, same_page=True)
        link = discover(page, slug)
        time.sleep(10.1)
        blob = nzfetch.fetch_bytes(link, allowed_hosts=[HOST], timeout=15, max_bytes=500_000, same_page=True)[0]
        now = datetime.now(timezone.utc)
        rows, stamp = contacts(blob, args.directory, now)
        matches = [r for r in rows if (not args.name or plain(args.name) in plain(r["name"]))
                   and (not args.suburb or plain(args.suburb) == plain(r["suburb"]))
                   and (not args.postcode or args.postcode == r["postcode"])]
        if rows and not matches:
            raise Invalid(f"No match in {slug} workbook modified {stamp}. {NOTE}")
        meta = source()
        meta.update(directory=slug, workbook=link, latest_data=stamp, latest_data_field="workbook modified",
                    total=len(rows), returned=len(matches), paging_complete=True, notice=NOTE)
        if not rows:
            meta["notice"] += " No facilities listed in this workbook. Registration is unknown."
        if now - datetime.fromisoformat(stamp[:-1] + "+00:00") > timedelta(days=366):
            meta["notice"] += " Workbook over 366 days old. Contacts may have changed."
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), source())
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, f"Unexpected response: {exc}", source())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Network error: {exc}", source(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError,
            zipfile.BadZipFile, zlib.error, RuntimeError, EOFError) as exc:
        return error_envelope(6, f"Cannot verify contact list: {exc}", source())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{directory} | {returned} of {total} | workbook modified {latest_data} | {notice}".format(**meta))
        for r in data["results"]:
            print("{name} | {address}, {suburb} {postcode} | {telephone} | row {row}".format(**r))
        print("{workbook}\n{licence} | {source_url} | retrieved {retrieved_at}".format(**meta))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
