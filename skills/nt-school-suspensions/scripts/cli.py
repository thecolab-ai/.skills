#!/usr/bin/env python3
"""Read NT government school suspension reports by region and reporting period."""
import hashlib
import html
import unicodedata
import argparse
import time
from datetime import date, datetime, timedelta, timezone
import io
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "data.nt.gov.au"
BASE = "https://data.nt.gov.au/dataset/"
OWNER = "Northern Territory Department of Education and Training"
LICENCE = "License not specified"
PERIODS = {
    "2026-s1": ("Semester 1 2026", "school-suspension-semester-1-2026-by-region",
                "open-data-school-suspensions-semester-1-2026-by-region.xlsx"),
    "2025": ("2025", "school-suspensions-2025-by-region", "school-suspensions-2025-by-region.xlsx"),
    "2025-s2": ("Semester 2 2025", "school-suspensions-2025-by-region", "school-suspensions-semester-2-2025-by-region.xlsx"),
    "2025-s1": ("Semester 1 2025", "school-suspensions-semester-1-2025-by-region",
                "school-suspensions-semester-1-2025-by-region.xlsx"),
}
REGIONS = ("Barkly", "Big Rivers", "Central", "Darwin", "East Arnhem", "Top End")
HEADERS = {"B": "Region", "C": "Average Enrolment", "D": "Number of Students Suspended"}
TOTAL = {"B": "NT Total", "C": "NT Average Enrolment", "D": "Number of Individual Students Suspended",
         "E": "Individual Students Suspended as a proportion of NT Average Enrolement"}
NOTICE = ("Indicative NT government school data, subject to revision. Each suspended student counts once per "
          "region and once in the NT total. Never sum regions or semesters to get unique students. "
          "Percentages are published shares of average enrolment.")
# Transcribed from the department's Regional Suspension Summary, page 1.
# Use only after checking the exact PDF and the corresponding XLSX counts.
SUMMARY_SHA256 = "433a1352241da97756be52c028720491a543ddaec2493afbff2050c32eb43346"
SUMMARY_REGIONS = {
    "Barkly Region": (1243, 25, 2.0), "Big Rivers Region": (3521, 190, 5.4),
    "Central Region": (4096, 52, 1.3), "Darwin Region": (11413, 114, 1.0),
    "East Arnhem Region": (2620, 22, 0.8), "Top End Region": (9508, 274, 2.9),
}
ACST = timezone(timedelta(hours=9, minutes=30))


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


def download(url, filename, today, licence):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000)
    if final.partition("#")[0].removesuffix("/") != url:
        raise ValueError("Redirect changed the source page")
    page = body.decode("utf-8")
    if ("school suspension" not in page.lower() or f'"dc:rights">{licence}<' not in page
            or "</html>" not in page or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Unexpected dataset page or licence")
    label, = re.findall(r'Last Updated</th>\s*<td class="dataset-details">\s*([^<]+)</td>', page)
    updated = datetime.strptime(label.strip(), "%d %B %Y").date()
    if updated > today:
        raise ValueError("Future dataset update")
    links = re.findall(r'href="(https://data\.nt\.gov\.au/dataset/[a-f0-9-]+/resource/[a-f0-9-]+/download/[a-z0-9.-]+\.xlsx)"', page)
    link, = [v for v in links if v.endswith("/" + filename)]
    time.sleep(10)  # Portal crawl delay
    raw, _, final = nzfetch.fetch_bytes(link, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
    if final != link:
        raise ValueError("Unexpected workbook redirect")
    return raw, link, updated, page


def verified_summary(page):
    links = re.findall(r'href="(https://data\.nt\.gov\.au/dataset/[a-f0-9-]+/resource/[a-f0-9-]+/'
                       r'download/regional-suspension-summary-semester-1-v\.1\.pdf)"', page)
    if len(links) != 1:
        raise ValueError("Missing or ambiguous semester 1 2025 PDF link")
    summary, = links
    time.sleep(10)
    pdf, _, final = nzfetch.fetch_bytes(summary, allowed_hosts={HOST}, timeout=20, max_bytes=3_000_000)
    if final != summary or hashlib.sha256(pdf).hexdigest() != SUMMARY_SHA256:
        raise ValueError("Semester 1 2025 PDF changed or redirected. Check the published summary")
    return summary


def sheet(book, number, shared):
    xml = ET.fromstring(book.read(f"xl/worksheets/sheet{number}.xml"))
    rows = {}
    for position, row in enumerate(xml.findall("{*}sheetData/{*}row"), 1):
        index = row.get("r", "")
        if not index.isdecimal():
            rows[f"at position {position}"] = {"invalid": True}
            continue
        if index in rows:
            if index not in {"5", "6", "7", "8", "9", "10", "13"}:
                raise ValueError("Repeated worksheet heading or notes")
            rows[index]["invalid"] = True
            continue
        values = {}
        for cell in row.findall("{*}c"):
            ref = cell.get("r", "")
            if not re.fullmatch("[A-Z]" + index, ref) or ref[0] in values:
                if index not in {"5", "6", "7", "8", "9", "10", "13"}:
                    raise ValueError("Bad worksheet column reference")
                values["invalid"] = True
                continue
            val = cell.findtext("{*}v")
            if not val:
                continue
            kind = cell.get("t", "n")
            if kind == "s" and val.isdecimal() and len(val) <= 9 and int(val) < len(shared):
                val = shared[int(val)]
            elif kind not in ("n", "str"):
                val = ""
            values[ref[0]] = val.strip()
        rows[index] = values
    return rows


def workbook(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as book:
        if sum(i.file_size for i in book.infolist()) > 5_000_000 or len(set(book.namelist())) != len(book.namelist()):
            raise ValueError("Oversize or duplicate workbook parts")
        doc = ET.fromstring(book.read("xl/workbook.xml"))
        names = [s.get("name") for s in doc.findall("{*}sheets/{*}sheet")]
        props = doc.find("{*}workbookPr")
        if names != ["Suspensions by Region"] or (props is not None and props.get("date1904", "0") != "0"):
            raise ValueError("Changed sheets or date system")
        shared = ["".join(s.itertext()) for s in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        return sheet(book, 1, shared)


def parse(raw, period, updated):
    try:
        table = workbook(raw)
    except (zlib.error, zipfile.BadZipFile, EOFError) as exc:
        raise ValueError("Damaged or incomplete XLSX archive") from exc
    label = PERIODS[period][0]
    older = period == "2025-s1"
    if (not table.pop("1")["A"].startswith("Average Enrolments and Suspensions by Region " + label + " ")
            or table.pop("3")["C"].replace(",", "") != label):
        raise ValueError("Wrong reporting period")
    year = int(period[:4])
    earliest = date(year, 6, 1) if period.endswith("s1") else date(year, 12, 1)
    if updated < earliest:
        raise ValueError("Portal date predates reporting period")
    expected = dict(HEADERS)
    notes = table.pop("12" if older else "15")["B"]
    if "nt government schools only" not in notes.lower():
        raise ValueError("Unverified school coverage")
    as_of = None
    if not older:
        expected["E"] = "Proportion of Students Suspended"
        stamp, = re.findall(r"as at (\d{2}/\d{2}/\d{4})", notes)
        as_of = datetime.strptime(stamp, "%d/%m/%Y").date()
        if not earliest <= as_of <= updated or "only counted once in the total" not in notes:
            raise ValueError("Unverified data date or NT counting method")
        if table.pop("12") != TOTAL:
            raise ValueError("Changed NT total headings")
    if table.pop("4") != expected:
        raise ValueError("Changed school suspension headings")
    results, skipped = [], []
    labels = [r + " Region" for r in REGIONS]
    candidates = {name: [] for name in labels}
    if not older:
        candidates["NT Total"] = [("13", table.pop("13", {}))]
    for number, cells in table.items():
        if not cells:
            continue
        name = cells.get("B")
        if name not in labels:
            skipped.append(f"Unrecognised row {number}")
            continue
        candidates[name].append((number, cells))
    for name, items in candidates.items():
        if len(items) != 1:
            skipped.append(f"{name}: missing or duplicate")
            continue
        number, cells = items[0]
        try:
            if "invalid" in cells or (name == "NT Total" and set(cells) != set("CDE")):
                raise ValueError
            if not cells["C"].isdecimal() or not cells["D"].isdecimal():
                raise ValueError
            enrolment, suspended = int(cells["C"]), int(cells["D"])
            percent = None
            if not older:
                fraction = float(cells["E"])
                if not math.isfinite(fraction) or not 0 <= fraction <= 1:
                    raise ValueError
                percent = round(fraction * 100, 8)
            results.append(dict(region=name, average_enrolment=enrolment, students_suspended=suspended,
                                suspended_percent=percent, sheet_row=int(number)))
        except (ValueError, KeyError):
            skipped.append(f"{name} row {number}: missing or invalid figures")
    if not results:
        raise ValueError("No verifiable school suspension rows")
    return results, skipped, as_of


def period_key(value):
    for key, (label, _, _) in PERIODS.items():
        if plain(value) in (plain(key), plain(label)):
            return key
    return value


def lookup(argv):
    ap = Parser(description=__doc__, allow_abbrev=False)
    ap.add_argument("--period", type=period_key, choices=PERIODS, required=True, help="published year or semester")
    ap.add_argument("--region", help="region name or NT Total")
    ap.add_argument("--json", action="store_true")
    meta = provenance(BASE + PERIODS["2026-s1"][1], OWNER, licence=LICENCE)
    try:
        args = ap.parse_args(argv)
        label, slug, filename = PERIODS[args.period]
        url = BASE + slug
        licence = LICENCE if args.period == "2026-s1" else "Creative Commons Attribution"
        meta = provenance(url, OWNER, licence=licence)
        region = plain(args.region) if args.region is not None else None
        if region is not None and region != "nt total":
            region = region.removesuffix(" region")
            if region not in {plain(v) for v in REGIONS}:
                raise Invalid("Choose a region from " + ", ".join((*REGIONS, "NT Total")))
            region += " region"
        raw, link, updated, page = download(url, filename, datetime.now(ACST).date(), licence)
        rows, skipped, as_of = parse(raw, args.period, updated)
        summary = None
        if args.period == "2025-s1":
            try:
                summary = verified_summary(page)
            except (nzfetch.FetchError, ValueError) as exc:
                if region == "nt total":
                    raise
                skipped.append(f"NT Total, percentages and figures date unavailable. Cannot verify PDF ({exc})")
        meta = provenance(url, OWNER, licence=licence, latest_data=label)
        if summary:
            as_of = date(2025, 7, 14)
            if updated < as_of:
                raise ValueError("Portal update predates the summary figures")
            verified = []
            for row in rows:
                enrolment, suspended, percent = SUMMARY_REGIONS[row["region"]]
                if (enrolment, suspended) != (row["average_enrolment"], row["students_suspended"]):
                    skipped.append(row["region"] + ": workbook and PDF counts disagree")
                    continue
                row["suspended_percent"] = percent
                verified.append(row)
            if not verified:
                raise ValueError("Workbook and PDF counts disagree")
            rows = verified
            rows.append(dict(region="NT Total", average_enrolment=32402, students_suspended=677,
                             suspended_percent=2.1, sheet_row=None))
            meta["summary_url"] = summary
        meta.update(workbook_url=link, dataset_updated=updated.isoformat(), period=label,
                    figures_as_of=as_of.isoformat() if as_of else None, timezone="Australia/Darwin",
                    total=len(rows) + len(skipped), partial=bool(skipped), skipped_count=len(skipped),
                    skipped=skipped, paging_complete=True, notice=NOTICE)
        if summary:
            meta["notice"] += " The department's PDF summary supplies percentages, NT total and figures date."
        matches = [r for r in rows if not region or region == plain(r["region"])]
        if not matches:
            raise ValueError("No readable row for requested region")
        meta["returned"] = len(matches)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, IndexError, KeyError, ET.ParseError, RuntimeError) as exc:
        return error_envelope(6, f"Cannot verify NT school suspension workbook: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "entries |", m["period"], "| figures as of",
              m["figures_as_of"] or "unknown", "| updated", m["dataset_updated"], "| NT (ACST)")
        print(m["licence"], m["notice"])
        if "summary_url" in m:
            print(m["summary_url"])
        if m["partial"]:
            print("Partial, skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            pct = row["suspended_percent"]
            print(row["region"], "average enrolment", row["average_enrolment"], "students suspended",
                  row["students_suspended"], "percentage unknown" if pct is None else f"{pct}%")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
