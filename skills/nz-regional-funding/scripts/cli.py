#!/usr/bin/env python3
"""Look up projects and funding in the monthly Kānoa regional workbook."""
import html
import unicodedata
import argparse
from datetime import date, datetime, timedelta
from decimal import Decimal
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
import nztime
import nzfetch  # noqa: E402

HOST = "www.growregions.govt.nz"
BASE = "https://" + HOST
PAGE = BASE + "/established-funds/what-we-have-funded"
OWNER = "MBIE – Kānoa"
LICENCE = "Crown copyright CC BY-NC 4.0 unless otherwise indicated"
HEADERS = ["Region", "Fund", "Contract Status", "Funding Type", "Title", "Recipient/Organisation",
           "Approved Funding", "Contract Funding", "Paid Funding", "Forecast Spend", "Aggregate Approved",
           "Aggregate Contract", "Aggregate Paid", "Aggregate Forecast Spend", "Total Jobs", "Sector",
           "Lead Agency", "Allocation", "Approved Date", "Project Description"]
NOTE = ("NZD. Some data lag a month. Commercially sensitive projects excluded. Blank means unknown. "
        "Parent and aggregate figures may overlap project amounts. Do not sum them.")
SIZE = 25


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def normal(text):
    return plain(text)


def source(page):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Missing or incomplete funding page")
    url, = re.findall(r'href="(https://www\.growregions\.govt\.nz/assets/funding-announcements/'
                      r'all-kanoa-managed-projects-[\w-]+\.xlsx)"', page)
    period, = re.findall(r"All Kānoa managed projects as of ([A-Za-z]+ \d{4})\.", page)
    return url, datetime.strptime(period, "%B %Y").date()


def money(raw):
    if raw is None:
        return None
    if not re.fullmatch(r"\d{1,13}(?:\.\d{1,18})?", raw):
        raise ValueError("Invalid funding amount")
    value = Decimal(raw)
    cents = value.quantize(Decimal("0.01"))
    if abs(cents - value) > Decimal("0.000001"):
        raise ValueError("Check fractional cents")
    return str(cents)


def parse(raw, period, today):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        def read(name):
            if z.namelist().count(name) != 1 or z.getinfo(name).file_size > 5_000_000:
                raise ValueError("Unexpected workbook part")
            return ET.fromstring(z.read(name))

        book = read("xl/workbook.xml")
        tab, = book.findall("{*}sheets/{*}sheet")
        if (tab.get("name") != "Web Data" or tab.get("state", "visible") != "visible"
                or book.find("{*}workbookPr").get("date1904", "0") != "0"):
            raise ValueError("Unexpected worksheet or date system")
        sheet = read("xl/worksheets/sheet1.xml")
        shared = read("xl/sharedStrings.xml")
        strings = [" ".join("".join(el.itertext()).split()) for el in shared]

    rows = sheet.findall("{*}sheetData/{*}row")
    size = f"A1:T{len(rows)+1}"  # row 4 is omitted
    if (len(rows) < 5 or sheet.find("{*}dimension").get("ref") != size
            or any(c.get("hidden", "0") != "0" for c in sheet.findall("{*}cols/{*}col"))
            or len(strings) != int(shared.get("uniqueCount"))):
        raise ValueError("Changed project range or hidden columns")
    # Count references independently so an early failure in one row cannot
    # make the remaining cells look missing.
    if sum(c.get("t") == "s" for row in rows for c in row.findall("{*}c")) != int(shared.get("count")):
        raise ValueError("Missing workbook text cells")

    def values(row, number, letters):
        if row.get("r") != str(number) or row.get("hidden", "0") != "0":
            raise ValueError("Missing or hidden row")
        result = {}
        for col, cell in zip(letters, row.findall("{*}c"), strict=True):
            if cell.get("r") != f"{col}{number}" or cell.find("{*}f") is not None:
                raise ValueError("Missing or calculated cell")
            value = cell.findtext("{*}v")
            if cell.get("t") == "s":
                if not value or not value.isdigit() or (number > 5 and col in "GHIJKLMNOS"):
                    raise ValueError("Unexpected text cell")
                value = strings[int(value)]
            elif (cell.get("t", "n") != "n" or number <= 5
                  or (value is not None and col not in "GHIJKLMNOS")):
                raise ValueError("Unexpected cell type")
            result[col] = value
        return result

    title, stamp, note = [values(row, i, "A")["A"] for i, row in enumerate(rows[:3], 1)]
    if title != "All Kānoa - RDU projects" or "a month in arrears" not in note:
        raise ValueError("Check workbook title or reporting caveat")
    system = datetime.strptime(stamp, "System Date: %d %B %Y").date()
    if system.replace(day=1) != period or system > today:
        raise ValueError("Conflicting or future reporting dates")
    cols = "ABCDEFGHIJKLMNOPQRST"
    if list(values(rows[3], 5, cols).values()) != HEADERS:
        raise ValueError("Changed project columns")

    def project(i, x):
        identity = tuple(x.values())
        if identity in seen or not all(x[c] for c in "ABCDEFP"):
            raise ValueError(f"Duplicate or incomplete project row {i}")
        if x["O"] is not None and not re.fullmatch(r"[0-9]+(?:\.0+)?", x["O"]):
            raise ValueError("Invalid total jobs")
        approved = None
        if x["S"] is not None:
            if not re.fullmatch(r"\d{5}", x["S"]):
                raise ValueError("Invalid approval date")
            approved = date(1899, 12, 30) + timedelta(days=int(x["S"]))
            if approved > system:
                raise ValueError("Approval after report date")
        result = dict(
            workbook_row=i, region=x["A"], fund=x["B"], contract_status=x["C"],
            funding_type=x["D"], title=x["E"], recipient=x["F"], sector=x["P"],
            approved_date=approved.isoformat() if approved else None,
            approved_nzd=money(x["G"]), contract_nzd=money(x["H"]), paid_nzd=money(x["I"]),
            forecast_spend_nzd=money(x["J"]), aggregate_approved_nzd=money(x["K"]),
            aggregate_contract_nzd=money(x["L"]), aggregate_paid_nzd=money(x["M"]),
            aggregate_forecast_spend_nzd=money(x["N"]),
            total_jobs=int(x["O"].partition(".")[0]) if x["O"] is not None else None,
            lead_agency=x["Q"], allocation=x["R"], project_description=x["T"])
        seen.add(identity)
        return result

    projects, skipped, seen = [], [], set()
    for i, row in enumerate(rows[4:], 6):
        if row.get("r") != str(i) or row.get("hidden", "0") != "0":
            raise ValueError("Missing or hidden row")
        x = {}
        try:
            x = values(row, i, cols)
            projects.append(project(i, x))
        except (ValueError, IndexError):
            skipped.append(f"row {i}" + (f" ({x['E']})" if x.get("E") else ""))
    return system, projects, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", help="part of region label")
    parser.add_argument("--fund", help="part of fund name")
    parser.add_argument("--sector", help="part of sector label")
    parser.add_argument("--funding-type", help="part of funding type, e.g. Loan")
    parser.add_argument("--search", help="part of project title or recipient")
    parser.add_argument("--status", help="exact contract status")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = PAGE
    skipped = []

    def meta():
        return dict(provenance(url, OWNER, licence=LICENCE), partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)

    try:
        args = parser.parse_args(argv)
        if args.page < 1:
            raise InputError("Pages start at 1")
        filters = [args.region, args.fund, args.search, args.status, args.sector, args.funding_type]
        if any(v is not None and not normal(v) for v in filters):
            raise InputError("Supply nonblank filters")
        region, fund, term, status, sector, funding_type = map(normal, filters)
        alias = {"pgf": "provincial growth fund", "rif": "regional infrastructure fund"}.get(fund)
        request = dict(allowed_hosts={HOST}, timeout=18, max_bytes=1_500_000)
        raw, _, final = nzfetch.fetch_bytes(PAGE, **request)
        if final.removesuffix("/") != PAGE:
            raise ValueError("Redirect changed the funding index")
        url, period = source(raw.decode("utf-8"))
        today = datetime.now(nztime.NZ).date()
        raw, _, final = nzfetch.fetch_bytes(url, **request)
        if final != url:
            raise ValueError("Redirect changed the funding workbook")
        system, projects, skipped = parse(raw, period, today)
        rows = [r for r in projects if region in normal(r["region"])
                and (fund in normal(r["fund"]) or (alias and alias in normal(r["fund"])))
                and sector in normal(r["sector"]) and funding_type in normal(r["funding_type"])
                and (not status or status == normal(r["contract_status"]))
                and any(term in normal(r[k]) for k in ("title", "recipient"))]
        if not rows:
            if skipped:
                raise ValueError("Cannot establish a match in an incomplete workbook")
            raise InputError("No matching rows. Check filters and exact contract status.")
        pages = max(1, (len(rows) + SIZE - 1) // SIZE)
        if args.page > pages:
            raise InputError(f"Only {pages} pages of results")
        selected = rows[(args.page-1)*SIZE:args.page*SIZE]
        note = NOTE
        if (today - system).days > 70:
            note += " Stale release, more than 70 days old."
        return result_envelope(selected, dict(meta(), total=len(rows), listed=len(projects) + len(skipped), returned=len(selected),
                                              page=args.page, pages=pages, paging_complete=pages == 1,
                                              latest_data=system.isoformat(), page_url=PAGE, note=note))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, ET.ParseError,
            zipfile.BadZipFile, OverflowError, RuntimeError, EOFError, zlib.error) as exc:
        return error_envelope(6, f"Cannot verify Kānoa funding data: {exc}", meta())


def main(argv):
    data = lookup(argv)
    info = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
        return data.get("error", {}).get("code", 0)
    if info["partial"]:
        print("Partial. Skipped", info["skipped_count"], *info["skipped"], file=sys.stderr)
    if "error" in data:
        print(data["error"]["message"], info["source_url"], file=sys.stderr)
    else:
        print(OWNER, info["latest_data"], f"| {info['total']} matches in {info['listed']} rows",
              f"| page {info['page']} of {info['pages']}")
        print(info["note"])
        for row in data["results"]:
            print("Row", row["workbook_row"], row["title"], "|", row["recipient"])
            print(row["region"], row["sector"], row["fund"], row["funding_type"], row["contract_status"],
                  "approved date " + (row["approved_date"] or "unknown"), sep=" | ")
            print("Lead agency", row["lead_agency"] or "unknown", "| Allocation", row["allocation"] or "unknown",
                  "| Total jobs", row["total_jobs"] if row["total_jobs"] is not None else "unknown")
            if row["project_description"]:
                print(row["project_description"])
            for prefix in ("", "aggregate_"):
                amounts = [row[prefix + k + "_nzd"] for k in ("approved", "contract", "paid", "forecast_spend")]
                print("Aggregate" if prefix else "Row", "NZD approved / contract / paid / forecast spend",
                      " / ".join(a or "unknown" for a in amounts))
        print(LICENCE, info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
