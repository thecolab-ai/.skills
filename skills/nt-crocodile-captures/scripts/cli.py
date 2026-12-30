#!/usr/bin/env python3
"""Count NT daily crocodile capture records by region, zone and species."""
import html
import unicodedata
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from html import unescape
import io
import json
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://data.nt.gov.au/dataset/nt-crocodile-capture-zones-and-daily-count"
OWNER = "Parks and Wildlife Commission of the Northern Territory"
CREDIT = "Supplied by the Department of Environment, Parks and Water Security. Copyright Northern Territory Government."
BOOK = "Wildlife_CrocCaptureZones/Information/NT Crocodile Capture.xlsx"
ACST = timezone(timedelta(hours=9, minutes=30))
HEAD = dict(A="OBJECTID", B="DATE_CAPTURED", C="SCIENTIFIC_NAME", D="COMMON_NAME",
            K="REGION", L="ZONE_NAME")
SPECIES = {"C. porosus": "Saltwater", "C. johnstoni": "Freshwater"}
NOTICE = ("Daily capture records can include the method Destroyed. Data may lag or be revised. No trap coordinates. "
          "Missing combinations do not imply zero captures. These counts do not measure presence or safety.")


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


def species_name(value):
    return re.sub(r"^(salt|fresh) water$", r"\1water", plain(value))


def download():
    body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=["data.nt.gov.au"], timeout=15, max_bytes=300_000)
    if final.partition("#")[0].removesuffix("/") != URL:
        raise ValueError("Redirect changed the source page")
    page = body.decode("utf-8")
    if (re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)
            or "NT Crocodile Capture Zones and Daily Count" not in page or "</html>" not in page
            or "Creative Commons Attribution 4.0 International" not in page):
        raise ValueError("Unexpected NT dataset or licence")
    link, = [unescape(h) for h in re.findall(r'href="([^"]+)"', page) if "Wildlife_CrocCaptureZones.zip" in h]
    if not re.fullmatch(r"https://ftp-dlrm\.nt\.gov\.au/main\.html\?download&weblink=[a-f0-9]{32}"
                        r"&realfilename=Wildlife_CrocCaptureZones\.zip", link):
        raise ValueError("Changed public download link")
    raw, _, final = nzfetch.fetch_bytes(link, allowed_hosts=["ftp-dlrm.nt.gov.au"], timeout=35, max_bytes=4_000_000)
    expected, actual = urlsplit(link), urlsplit(final)
    params = sorted(parse_qsl(expected.query, keep_blank_values=True))
    if (actual.scheme != expected.scheme or actual.netloc.lower() != expected.netloc.lower()
            or actual.path != expected.path or sorted(parse_qsl(actual.query, keep_blank_values=True)) != params):
        raise ValueError("Unexpected download redirect")
    return raw


def check_size(archive):
    if (sum(f.file_size for f in archive.infolist()) > 12_000_000
            or len(set(archive.namelist())) != len(archive.namelist())):
        raise ValueError("Oversize or duplicate archive members")


def cells(row, strings, columns=HEAD):
    values = {}
    for c in row.findall("{*}c"):
        ref = c.attrib["r"]
        if ref[:1] not in columns:
            continue
        if ref != ref[0] + row.attrib["r"] or ref[0] in values or c.find("{*}f") is not None:
            raise ValueError("Unexpected cell reference or formula")
        value = c.findtext("{*}v") or ""
        if c.get("t") == "s" and value.isdecimal():
            value = strings[int(value)]
        elif c.get("t", "n") != "n" or (value and ref[0] in "CDEKL"):
            raise ValueError("Unexpected cell type")
        values[ref[0]] = value.strip()
    return values


def parse(raw, today):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        check_size(archive)
        stamp = date(*archive.getinfo(BOOK).date_time[:3])
        if stamp > today:
            raise ValueError("Workbook export in future")
        content = archive.read(BOOK)
    with zipfile.ZipFile(io.BytesIO(content)) as book:
        check_size(book)
        info = ET.fromstring(book.read("xl/workbook.xml"))
        if ([s.get("name") for s in info.findall(".//{*}sheet")] != ["About", "Daily capture", "Year total"]
                or any(p.get("date1904", "0") not in {"0", "false"} for p in info.findall("{*}workbookPr"))):
            raise ValueError("Unexpected worksheets or Excel date system")
        strings = ["".join(s.itertext()) for s in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        sheet = ET.fromstring(book.read("xl/worksheets/sheet2.xml"))
    dimension, = sheet.findall("{*}dimension")
    rows = sheet.findall("{*}sheetData/{*}row")
    if (not rows or dimension.get("ref") != f"A1:O{len(rows)}" or cells(rows[0], strings) != HEAD
            or any(r.get("r") != str(i) for i, r in enumerate(rows, 1))):
        raise ValueError("Changed headers or incomplete Daily capture sheet")

    method_header = cells(rows[0], strings, {"E"}).get("E")
    if method_header and method_header != "CAPTURE_METHOD":
        raise ValueError("Changed capture method heading")
    records, skipped, unreadable_methods = [], [], []
    for i, row in enumerate(rows[1:], 2):
        try:
            v = cells(row, strings)
            if v["A"] != str(i - 1) or not re.fullmatch(r"[0-9]{5}", v["B"]):
                raise ValueError("Invalid sequential ID or date")
            day = date(1899, 12, 30) + timedelta(days=int(v["B"]))
            species = SPECIES[v["C"]]
            region, zone = v["K"], v.get("L") or None
            if (not region or day > stamp or v["D"] != species + " Crocodile"
                    or any("\ufffd" in x or x.startswith("#") for x in (region, zone or ""))):
                raise ValueError("Invalid date, species or area")
        except (KeyError, ValueError, IndexError) as exc:
            skipped.append(f"Daily capture row {i}: {exc}")
            continue
        # A method is supplementary to the daily record. Never discard a
        # verified capture just because its method cannot be read.
        try:
            method = cells(row, strings, {"E"}).get("E") or "Unreported"
            if (not method_header and method != "Unreported") or "\ufffd" in method or method.startswith("#"):
                raise ValueError("Invalid capture method")
        except (ValueError, IndexError):
            method = "Unreadable"
            unreadable_methods.append(i)
        records.append((day.isoformat(), region, zone, species, method))
    if not records:
        raise ValueError("No verifiable daily captures")
    return records, skipped, stamp, unreadable_methods


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--period", required=True, help="YYYY or YYYY-MM in ACST")
    parser.add_argument("--region", help="exact management region")
    parser.add_argument("--zone", help="exact capture zone")
    parser.add_argument("--species", choices=["saltwater", "freshwater"], type=species_name)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        today = datetime.now(ACST).date()
        if (not re.fullmatch(r"[0-9]{4}(-(0[1-9]|1[0-2]))?", args.period)
                or args.period.startswith("0000") or args.period > today.isoformat()[:7]):
            raise Invalid("Choose a non-future year YYYY or month YYYY-MM")
        records, skipped, stamp, unreadable_methods = parse(download(), today)
        for pos, term in [(1, args.region), (2, args.zone)]:
            options = sorted({r[pos] for r in records if r[pos]})
            if skipped and plain(term) and plain(term) not in {plain(x) for x in options}:
                raise ValueError("Cannot verify area in incomplete capture records")
            if term is not None and (not plain(term) or plain(term) not in {plain(x) for x in options}):
                raise Invalid("Choose a published area: " + ", ".join(options))
        groups = defaultdict(list)
        methods = Counter()
        unknown = 0
        for day, region, zone, species, method in records:
            if (not day.startswith(args.period) or (args.region and plain(args.region) != plain(region))
                    or (args.species and args.species != species.lower())):
                continue
            if zone is None:
                unknown += 1
            if args.zone and plain(args.zone) != plain(zone or ""):
                continue
            groups[region, zone, species].append((day, method))
            methods[method] += 1
        rows = []
        for (r, z, s), captures in groups.items():
            days, labels = zip(*captures)
            rows.append(dict(region=r, zone=z, species=s, captures=len(days), first=min(days), last=max(days),
                             capture_methods=dict(Counter(labels))))
        if not rows and (skipped or (args.zone and unknown)):
            raise ValueError("No verified match in incomplete capture records")
        rows.sort(key=lambda r: (r["region"], r["zone"] or "", r["species"]))
        meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=max(r[0] for r in records))
        meta.update(export_date=stamp.isoformat(), period=args.period, time_zone="ACST (UTC+09:30)",
                    credit=CREDIT, notice=NOTICE, workbook_rows=len(records) + len(skipped),
                    unknown_zone_before_zone_filter=unknown, partial=bool(skipped or unknown or unreadable_methods),
                    unreadable_method_rows=unreadable_methods,
                    skipped=skipped, skipped_count=len(skipped),
                    capture_methods=dict(methods),
                    total_captures=sum(r["captures"] for r in rows) if rows else None,
                    total=len(rows), returned=len(rows), paging_complete=True)
        if (today - stamp).days > 14:
            meta["notice"] = "Workbook export over 14 days old. " + meta["notice"]
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}", meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, IndexError, ET.ParseError, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError) as exc:
        return error_envelope(6, f"Cannot verify capture data: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, "CC BY 4.0", URL)
        summary = ("{total_captures} captures in {returned} groups".format(**m) if data["results"]
                   else "No matching daily records. Capture count unknown")
        print("{period} ACST | {summary} | export {export_date} | "
              "latest workbook capture {latest_data} | retrieved {retrieved_at}".format(summary=summary, **{"latest_data": "unknown", **m}))
        print(m["notice"])
        if m["capture_methods"]:
            print("Capture methods", ", ".join(f"{k} {v}" for k, v in m["capture_methods"].items()))
        if m["partial"]:
            print("Partial. Unknown zones before zone filter:", m["unknown_zone_before_zone_filter"],
                  "Skipped:", m["skipped"], "Unreadable method rows:", m["unreadable_method_rows"])
        for r in data["results"]:
            print(r["region"], r["zone"] or "Unknown zone", r["species"], r["captures"], r["first"], r["last"],
                  ", ".join(f"{k} {v}" for k, v in r["capture_methods"].items()), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
