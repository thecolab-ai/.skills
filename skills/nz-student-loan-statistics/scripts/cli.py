#!/usr/bin/env python3
"""Read one quarter of Inland Revenue student loan statistics."""
import argparse
from calendar import monthrange
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

HOST = "www.ird.govt.nz"
BASE = "https://" + HOST
URL = BASE + "/about-us/tax-statistics/statistics-on-the-student-loan-scheme/datasets-for-student-loan-statistics"
OWNER = "Inland Revenue"
RIGHTS = "Crown copyright © Inland Revenue, CC BY 4.0 with exclusions. Reformatted."
GROUPS = ("nz_based", "overseas_based", "all")
COUNTS = ("New Zealand-based borrowers", "Overseas-based borrowers", "Total borrowers")
# Sheet name, heading, column labels and output keys. Read stored dollars before Excel display scaling.
TABLES = {
    "borrowers": ("Borrowers", "Number of borrowers by quarter", COUNTS, GROUPS),
    "nominal_balance": ("Nominal loan Balance", "Nominal student loan balances by quarter",
                        ("New Zealand-based borrowers ($m)", "Overseas-based borrowers ($m)",
                         "All borrowers ($m)"), GROUPS),
    "median_balance": ("Median loan balance", "Median student loan balance by quarter",
                       ("All borrowers",), ("all",)),
    "repayments": ("Repayments", "Student loan repayments by quarter",
                   ("Repayments from New Zealand-based borrowers ($m)",
                    "Repayments from Overseas-based borrowers ($m)",
                    "Total repayments directly from borrowers ($m)",
                    "Repayments made through employer deductions ($m)",
                    "Total repayments (borrowers + employers) ($m)"),
                   ("nz_direct", "overseas_direct", "direct_total", "employer_deductions", "all")),
    "overdue_borrowers": ("Overdue borrowers", "Number of student loan borrowers with overdue repayments by quarter",
                          COUNTS, GROUPS),
    "overdue_repayments": ("Overdue repayments", "Total amount of overdue student loan repayments by quarter",
                            ("New Zealand-based borrower repayments ($m)", "Overseas-based borrower repayments ($m)",
                             "Total repayments ($m)"), GROUPS),
}
DETAILS = {
    "compliance": ("Compliance", "Percent of student loan borrowers that meet their obligations",
                   ("New Zealand-based borrowers meeting obligations", "Overseas-based borrowers meeting obligations",
                    "Overall borrowers meeting obligations"), GROUPS),
    "overdue_detail": ("Overdue repayments detail",
                       "Overdue student Loan repayments by assessment, penalties and interest by quarter",
                       ("Assessed", "Penalties and interest", "Totals") * 3, GROUPS),
}


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def quarter(day):
    if day.month % 3:
        raise ValueError("Not a quarter month")
    return day.replace(day=monthrange(day.year, day.month)[1])


class Listing(HTMLParser):
    """Require the selected download to be visible on a single listing page."""

    def __init__(self):
        super().__init__()
        self.links = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        attrs = {k: v or "" for k, v in attrs}
        if "next" in attrs.get("rel", "").lower().split():
            raise ValueError("Incomplete listing")
        if tag in "area base br col embed hr img input link meta param source track wbr".split():
            return
        hidden = (self.stack and self.stack[-1][1]) or (
            tag in ("del", "s", "strike", "template", "script", "style", "noscript")
            or "hidden" in attrs or attrs.get("aria-hidden", "").lower() == "true"
            or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden|text-decoration[^:]*:[^;]*line-through",
                         attrs.get("style", ""), re.I))
        self.stack.append((tag, hidden))
        if tag == "a" and not hidden:
            self.links.append(attrs.get("href"))

    def handle_endtag(self, tag):
        for i in reversed(range(len(self.stack))):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def verify(self, body, link):
        self.feed(body)
        self.close()
        if self.links.count(link) != 1:
            raise ValueError("Missing or withdrawn workbook")


def release(body, today):
    if ("<title>Datasets for student loan statistics</title>" not in body
            or not body.rstrip().endswith("</html>")):
        raise ValueError("Unexpected or incomplete dataset listing")
    link, = re.findall(r'href=["\x27]?(/-/media/[\w./-]+/student-loan-statistics\.xlsx(?:\?modified=\d+)?)(?=["\x27\s>])', body)
    stamp, = re.findall(r"Updated student loan statistics as at (\d{1,2} \w+ \d{4})", body)
    updated, = re.findall(r'class="ir-latest-date-value">([^<]+)</span>', body)
    end = datetime.strptime(stamp, "%d %B %Y").date()
    published = datetime.strptime(updated.strip(), "%d %b %Y").date()
    if quarter(end) != end or not end <= published <= today:
        raise ValueError("Future or inconsistent quarterly release")
    Listing().verify(body, link)
    return BASE + link, end, published


def sheet_rows(sheet, strings, formats):
    for line in sheet.findall(".//{*}sheetData/{*}row"):
        if line.get("hidden") in ("1", "true"):
            continue
        row = {}
        for cell in line.findall("{*}c"):
            key = cell.get("r", "")
            if not re.fullmatch(r"[A-Z]+[0-9]+", key):
                raise ValueError("Invalid column")
            col = key.rstrip("0123456789")
            if key != col + line.get("r", "") or col in row:
                raise ValueError("Misaligned cells")
            value = cell.findtext("{*}v")
            if not value:
                continue
            if cell.get("t") == "s" and value.isdigit():
                row[col] = strings[int(value)]
            elif cell.get("t", "n") == "n":
                row[col] = (value, formats[int(cell.get("s", "0"))])
            else:
                row[col] = None
        if row:
            yield row


def amount(cell, unit, key):
    if not isinstance(cell, tuple):
        raise ValueError("Non-numeric cell")
    value, fmt = cell
    if unit == "people":
        if fmt != "3" or not re.fullmatch(r"[0-9]{1,9}", value):
            raise ValueError("Unknown count format")
        return int(value)
    if unit == "percent":
        if fmt != "0.0%" or not re.fullmatch(r"(?:0(?:\.[0-9]+)?|1(?:\.0+)?)", value):
            raise ValueError("Unverified percentage")
        return float((Decimal(value) * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
    allowed = {"median_balance": {'"$"#,##0'}, "overdue_detail": {"0.00,,,"}}
    if (fmt not in allowed.get(key, {"#,000,,", "0.0,,", '"$"#,000,,'})
            or not re.fullmatch(r"[0-9]{1,14}(?:\.[0-9]+)?", value)):
        raise ValueError("Unverified NZD scale or value")
    return float(Decimal(value).quantize(Decimal("0.01")))


def observation(rows, key, selected, latest):
    _, title, headers, fields = (DETAILS if key in DETAILS else TABLES)[key]
    if rows[0].get("A") != title:
        raise ValueError("Wrong table heading")
    detail = key == "overdue_detail"
    period = "Quarter ending" if detail else "Period"
    start, = [i for i, row in enumerate(rows) if row.get("A") == period]
    columns = "BCDFGHJKL" if detail else "BCDEF"[:len(headers)]
    if detail and tuple(rows[start - 1].get(c) for c in "BFJ") != (
            "New Zealand-based borrowers ($b)", "Overseas-based borrowers ($b)", "Combined ($b)"):
        raise ValueError("Changed overdue groups or units")
    if tuple(rows[start].get(c) for c in columns) != headers:
        raise ValueError("Changed column labels")
    periods = {}
    for row in rows[start + 1:]:
        if row.get("A") == "Source:":
            break
        cell = row.get("A")
        if not isinstance(cell, tuple) or not re.fullmatch(r"[0-9]{5}", cell[0]):
            raise ValueError("Unknown period")
        day = date(1899, 12, 30) + timedelta(days=int(cell[0]))
        end = quarter(day)
        if day.day != 1 and day != end or end in periods:
            raise ValueError("Unexpected or duplicate quarter")
        periods[end] = row
    if not periods or max(periods) != latest or selected not in periods:
        raise ValueError("Missing or inconsistent period")
    unit = "people" if key.endswith("borrowers") else "NZD"
    if key == "compliance":
        unit = "percent"
    values = [amount(periods[selected].get(c), unit, key) for c in columns]
    warnings = []
    if key == "compliance":
        return dict(measure=key, unit=unit, **dict(zip(fields, values))), warnings
    if detail:
        result = dict(measure=key, unit=unit)
        for i, field in enumerate(fields):
            assessed, charges, total = values[3*i:3*i+3]
            result[field] = dict(assessed=assessed, penalties_and_interest=charges, total=total)
            if abs(assessed + charges - total) > 0.005:
                warnings.append(f"{key} published {field} total differs from sum of components")
        for part in result["all"]:
            if abs(result["nz_based"][part] + result["overseas_based"][part] - result["all"][part]) > 0.005:
                warnings.append(f"{key} combined {part} differs from sum of locations")
        return result, warnings
    for i in range(2, len(values), 2):
        if abs(values[i-2] + values[i-1] - values[i]) > 0.005:
            warnings.append(f"{key} published {fields[i]} differs from sum of components")
    return dict(measure=key, unit=unit, **dict(zip(fields, values))), warnings


def workbook(raw, selected, latest, details=False):
    tables = TABLES | DETAILS if details else TABLES
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        def xml(path):
            path = "xl/" + path
            if z.namelist().count(path) != 1 or z.getinfo(path).file_size > 2_000_000:
                raise ValueError("Missing or oversized workbook part")
            return ET.fromstring(z.read(path))

        book = xml("workbook.xml")
        if any(p.get("date1904") in ("1", "true") for p in book.findall("{*}workbookPr")):
            raise ValueError("Changed workbook calendar")
        sheets = book.findall(".//{*}sheet")
        rels = xml("_rels/workbook.xml.rels")
        styles = xml("styles.xml")
        codes = {c.get("numFmtId"): c.get("formatCode") for c in styles.findall("{*}numFmts/{*}numFmt")}
        formats = [codes.get(x.get("numFmtId"), x.get("numFmtId")) for x in styles.findall("{*}cellXfs/{*}xf")]
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t")).strip() for s in xml("sharedStrings.xml")]
        results, skipped, warnings = [], [], []
        for key, (name, *_) in tables.items():
            try:
                sheet, = [s for s in sheets if s.get("name", "").strip() == name and s.get("state", "visible") == "visible"]
                rid = sheet.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                target, = [r.get("Target", "") for r in rels if r.get("Id") == rid]
                if not re.fullmatch(r"worksheets/sheet[0-9]+\.xml", target):
                    raise ValueError("Unexpected sheet reference")
                rows = list(sheet_rows(xml(target), strings, formats))
                result, issues = observation(rows, key, selected, latest)
                results.append(result)
                warnings.extend(issues)
            except (ValueError, ET.ParseError, IndexError) as exc:
                skipped.append(dict(measure=key, reason=str(exc)))
        by_key = {r["measure"]: r for r in results}
        if "overdue_detail" in by_key and "overdue_repayments" in by_key:
            for field in GROUPS:
                if by_key["overdue_detail"][field]["total"] != by_key["overdue_repayments"][field]:
                    warnings.append(f"Published {field} overdue totals differ between tables")
        if not results:
            raise ValueError("No verifiable tables for this quarter")
        return results, skipped, warnings


def download(url, **options):
    body, _, final_url = nzfetch.fetch_bytes(url, **options)
    if final_url != url:
        raise ValueError("Unexpected redirect from published source")
    return body


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--quarter", help="Quarter end YYYY-MM-DD, default latest")
    parser.add_argument("--details", action="store_true", help="Include compliance and overdue breakdown tables")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        selected = None
        if args.quarter is not None:
            try:
                selected = date.fromisoformat(args.quarter)
                if selected != quarter(selected) or selected.isoformat() != args.quarter:
                    raise ValueError()
            except ValueError:
                raise Invalid("Supply the quarter end as YYYY-MM-DD") from None
        page = download(URL, allowed_hosts={HOST}, timeout=15, max_bytes=500_000).decode("utf-8")
        today = datetime.now(NZ).date()
        link, latest, published = release(page, today)
        selected = selected or latest
        if not date(2012, 9, 30) <= selected <= latest:
            raise Invalid(f"Choose a quarter end from 2012-09-30 to {latest}")
        raw = download(link, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
        results, skipped, warnings = workbook(raw, selected, latest, args.details)
        meta = provenance(link, OWNER, licence=RIGHTS, latest_data=latest.isoformat())
        meta.update(dataset=URL, page_updated=published.isoformat(), quarter_ended=selected.isoformat(),
                    total=len(results) + len(skipped), returned=len(results), skipped_count=len(skipped), skipped=skipped,
                    partial=bool(skipped or warnings), warnings=warnings, paging_complete=True,
                    note="NZD amounts in dollars. Repayments cover the quarter. Other figures are at quarter end. "
                         "The median covers all borrowers. Direct repayments exclude employer deductions.")
        if args.details:
            meta["note"] += (" Compliance is the percentage meeting repayment obligations. Overdue detail "
                             "separates assessed amounts from combined penalties and interest in NZD.")
        if (today - latest).days > 200:
            meta["note"] += " Latest quarterly period ended over 200 days ago. Data may be stale."
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError, zipfile.BadZipFile, zlib.error, RuntimeError, EOFError) as exc:
        return error_envelope(6, f"Cannot verify student loan statistics: {exc}", meta)


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(result.get("error", {}).get("code", 0))
