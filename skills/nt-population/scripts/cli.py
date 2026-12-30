#!/usr/bin/env python3
"""Read NT Health annual service region and health district population estimates."""
import html
import unicodedata
import argparse
import time
from datetime import datetime, timedelta, timezone
import io
from itertools import product
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Health Statistics and Informatics, NT Health"
HOST = "data.nt.gov.au"
ACST = timezone(timedelta(hours=9, minutes=30))
URL = {"regions": "https://data.nt.gov.au/dataset/nt-government-regions-1986-2025",
       "districts": "https://data.nt.gov.au/dataset/population-estimates-for-health-districts-1971-to-2025"}
SERIES = {"regions": ("NTG Service Regions", 1986, "Creative Commons Attribution"),
          "districts": ("Health Districts", 1971, "License not specified")}
END = 2025
AGES = {f"{i}-{i+4}": (i,) for i in range(0, 85, 5)}
AGES["85+"] = (85,)
AGES["65+"] = (65, 70, 75, 80, 85)
STARTS = tuple(range(0, 86, 5))
SEXES = ("Male", "Female")
GROUPS = ("Aboriginal", "Non-Aboriginal")
NOTICE = ("Sum of NT Health rounded population estimates in people. Health districts and NTG service regions "
          "differ and must not be added together. NT Health flags instability in small groups and limits "
          "NTG region estimates to service planning, excluding health statistical reporting.")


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


def download(series, today):
    label, start, licence = SERIES[series]
    body, _, final = nzfetch.fetch_bytes(URL[series], allowed_hosts=[HOST], timeout=15, max_bytes=300_000)
    if final.partition("#")[0].removesuffix("/") != URL[series]:
        raise ValueError("Redirect changed the source page")
    page = body.decode("utf-8")
    if (f"Population estimates for {label} ({start} to {END})" not in page or licence not in page
            or "</html>" not in page or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Unexpected portal coverage or licence")
    stamp, = re.findall(r'Last Updated</th>\s*<td class="dataset-details">\s*([^<]+)</td>', page)
    updated = datetime.strptime(stamp.strip(), "%d %B %Y").date()
    if updated.year != END + 1 or updated > today:
        raise ValueError("Unexpected or future population release")
    url, = re.findall(r'href="(https://data\.nt\.gov\.au/dataset/[a-f0-9-]+/resource/[a-f0-9-]+/'
                      r'download/[a-z0-9_.-]+\.xlsx)"', page)
    time.sleep(10)  # Portal crawl delay
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=25, max_bytes=2_000_000)
    if final != url:
        raise ValueError("Changed workbook destination")
    return raw, url, updated


def values(row):
    fields = {}
    for c in row.findall("{*}c"):
        ref = c.attrib["r"]
        if (not re.fullmatch("[A-G]" + row.attrib["r"], ref) or ref[0] in fields
                or c.find("{*}f") is not None):
            raise ValueError("Unexpected cell reference or formula")
        numeric = row.attrib["r"] != "1" and ref[0] in "AG"
        if numeric and c.get("t", "n") == "n":
            fields[ref[0]] = c.findtext("{*}v") or ""
        elif not numeric and c.get("t") == "inlineStr":
            fields[ref[0]] = c.findtext("{*}is/{*}t") or ""
        else:
            raise ValueError("Changed cell type")
    return [fields.get(k, "") for k in "ABCDEFG"]


def parse(raw, series, year):
    with zipfile.ZipFile(io.BytesIO(raw)) as book:
        if sum(f.file_size for f in book.infolist()) > 18_000_000 or len(set(book.namelist())) != len(book.namelist()):
            raise ValueError("Unexpected workbook size or duplicate files")
        info = ET.fromstring(book.read("xl/workbook.xml"))
        if [s.get("name") for s in info.findall(".//{*}sheet")] != ["Sheet1"]:
            raise ValueError("Changed worksheets")
        sheet = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    dimension, = sheet.findall("{*}dimension")
    rows = sheet.findall("{*}sheetData/{*}row")
    region = series == "regions"
    cols = ["Aboriginal status", "Region"] if region else ["Indigenous status", "District"]
    if (len(rows) < 2 or dimension.get("ref") != f"A1:G{len(rows)}"
            or rows[0].get("r") != "1"
            or values(rows[0]) != ["Year", "Status", "Sex", "Age Group", *cols, "Population"]):
        raise ValueError("Incomplete sheet or changed headings")
    bands = {(str(i) if region else f"{i:02d}") + ("+" if i == 85 else "-"): i for i in STARTS}
    years = set(range(SERIES[series][1], END+1))
    records, skipped, areas, seen_years = {}, [], set(), set()
    for i, row in enumerate(rows[1:], 2):
        try:
            if row.get("r") != str(i):
                raise ValueError("Invalid worksheet row reference")
            y, revision, sex, band, group, area, n = values(row)
            if (not re.fullmatch(r"[0-9]{4}", y) or int(y) not in years or not re.fullmatch(r"[A-Za-z][A-Za-z -]*", area)
                    or sex not in SEXES or group not in GROUPS or band not in bands):
                raise ValueError("Unknown population categories")
            areas.add(area)
            seen_years.add(int(y))
            if int(y) != year:
                continue
            key = area, sex, bands[band], group
            if key in records:
                records[key] = None
                raise ValueError("Duplicate population group")
            if revision not in {"Final", "Preliminary", "Revised"} or not re.fullmatch(r"[0-9]{1,6}", n):
                # Reserve the group even if a later duplicate has a valid count.
                records[key] = None
                raise ValueError("Invalid estimate or revision")
            records[key] = (revision, int(n))
        except (ValueError, KeyError) as exc:
            skipped.append(f"Sheet1 row {i}: {exc}")
    if seen_years != years or not areas:
        raise ValueError("Missing years or areas")
    return records, sorted(areas), skipped


def canonical(choices):
    labels = {plain(label): label for label in choices}
    return lambda value: labels.get(plain(value), value)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("series", choices=SERIES, type=canonical(SERIES))
    parser.add_argument("--year", required=True, help="published year through 2025")
    parser.add_argument("--area", help="exact source area name")
    parser.add_argument("--age-group", choices=AGES, type=canonical(AGES))
    parser.add_argument("--sex", choices=SEXES, type=canonical(SEXES))
    parser.add_argument("--group", choices=GROUPS, type=canonical(GROUPS), help="published Aboriginal status")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL["regions"], OWNER)
    try:
        args = parser.parse_args(argv)
        series = args.series
        name, start, licence = SERIES[series]
        meta = provenance(URL[series], OWNER, licence=licence)
        if not re.fullmatch(r"[0-9]{4}", args.year) or not start <= int(args.year) <= END:
            raise Invalid(f"Choose a year from {start} through {END}")
        if args.area is not None and not args.area.strip():
            raise Invalid("Area must not be empty")
        today = datetime.now(ACST).date()
        raw, link, updated = download(series, today)
        records, areas, skipped = parse(raw, series, int(args.year))
        selected = [a for a in areas if not args.area or plain(args.area) == plain(a)]
        if not selected:
            if skipped:
                raise ValueError("Cannot verify requested area in incomplete estimates")
            raise Invalid("Unknown area. Choose from " + ", ".join(areas))
        sexes = (args.sex,) if args.sex else SEXES
        groups = (args.group,) if args.group else GROUPS
        bands = AGES[args.age_group] if args.age_group else STARTS
        rows = []
        for area in selected:
            cells = [records.get((area, s, b, g)) for s, b, g in product(sexes, bands, groups)]
            revisions = {c[0] for c in cells if c is not None}
            if None in cells or len(revisions) != 1:
                skipped.append(area + ": incomplete, duplicate or inconsistent estimates")
                continue
            rows.append(dict(area=area, year=int(args.year), revision=revisions.pop(),
                             people=sum(c[1] for c in cells), cells_summed=len(cells)))
        meta = provenance(URL[series], OWNER, licence=licence, latest_data=updated.isoformat())
        meta.update(workbook_url=link, dataset_updated=updated.isoformat(), series=name, first_year=start, last_year=END,
                    sex=args.sex or "All", age_group=args.age_group or "All", aboriginal_status=args.group or "All",
                    unit="estimated people", notice=NOTICE, total=len(selected), returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if not rows:
            raise ValueError("No complete estimate for requested groups. " + ", ".join(skipped[-len(selected):]))
        if (today - updated).days > 400:
            meta["notice"] = "Dataset update over 400 days old. " + meta["notice"]
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}", meta,
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, ET.ParseError, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError) as exc:
        return error_envelope(6, f"Cannot verify NT population: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], m["licence"])
        print("{series} | updated {dataset_updated} | retrieved {retrieved_at} | {returned} of {total} areas".format(**m))
        print("Sex {sex} | age group {age_group} | Aboriginal status {aboriginal_status}".format(**m))
        print(m["notice"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print("{area} | {year} | {people} estimated people | {revision}".format(**r))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
