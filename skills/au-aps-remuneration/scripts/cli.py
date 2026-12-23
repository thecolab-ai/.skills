#!/usr/bin/env python3
"""Read classification-level Australian Public Service remuneration distributions."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.apsc.gov.au"
BASE = "https://" + HOST
INDEX = BASE + "/remuneration-report"
OWNER = "Australian Public Service Commission"
COPYRIGHT = BASE + "/copyright"
LEVELS = ["Graduate", "APS 1", "APS 2", "APS 3", "APS 4", "APS 5", "APS 6",
          "EL 1", "EL 2", "SES 1", "SES 2", "SES 3"]
HEADERS = ["Number of employees", "Min", "P5", "Q1", "Median", "Q3", "P95", "Max", "Average"]
METRICS = ("minimum", "p5", "q1", "median", "q3", "p95", "maximum", "average")
NOTE = ("Survey snapshot. Full-time equivalent, annualised, rounded to whole AUD. "
        "Counts apply to each component. No individual salary or current pay entitlement implied.")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def key(label):
    return "".join(label.casefold().split())


def page(url):
    html = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=1500000)
    require("</html>" in html, "truncated report page")
    return re.sub(r"<!--.*?-->", "", html, flags=re.S)


def discover(meta, today):
    index = page(INDEX)
    releases = re.findall(r'href="(/remuneration-reports/aps-remuneration-data-31-december-(20\d\d))"'
                          r'[^>]*>APS Remuneration Data 31 December \2</a>', index)
    require(releases, "missing APS report list")
    path, year = max(releases, key=lambda x: x[1])
    listed = re.findall(r'aps-remuneration-data-31-december-(20\d\d)', index)
    require(max(listed) == year, "possible newer survey")
    report = page(BASE + path)
    require("APS Remuneration Data 31 December " + year in report, "different report")
    stamp, = re.findall(r'Published</div>\s*<div[^>]*><time datetime="(\d{4}-\d\d-\d\d)T', report)
    published = datetime.strptime(stamp, "%Y-%m-%d").date()
    snapshot = datetime(int(year), 12, 31).date()
    require(snapshot <= published <= today, "unverified publication date")
    appendix, = re.findall(r'href="(/[-a-z0-9/]+)"[^>]*>Appendix 3: Data tables</a>', report)
    links = re.findall(r'href="(/sites/default/files/\d{4}-\d{2}/' + year
                       + r'%20Remuneration%20Data%20Tables%201-\d+\.xlsx)"', page(BASE + appendix))
    require(len(links) == 1, "expected one matching data workbook")
    meta.update(source_url=BASE + links[0], report_url=BASE + path, appendix_url=BASE + appendix,
                latest_data=snapshot.isoformat(), published=stamp, note=NOTE, currency="AUD",
                licence=f"© Commonwealth of Australia {published.year}. Based on APSC APS Remuneration Data "
                        f"31 December {year}, selected and rounded. CC BY 4.0 with exceptions. {COPYRIGHT}",
                stale_warning="Survey snapshot is over 18 months old" if (today-snapshot).days > 548 else None)
    return year


def value(cell, strings):
    require(cell.find("{*}f") is None, "formula in data")
    raw = cell.findtext("{*}v", "")
    if cell.get("t") == "s":
        require(raw.isdecimal() and int(raw) < len(strings), "invalid string reference")
        raw = strings[int(raw)]
    else:
        require(cell.get("t", "n") == "n", "invalid cell type")
    require("\ufffd" not in raw, "damaged cell")
    return " ".join(raw.split())


def read_row(row, n, strings):
    require(row.get("hidden", "0") in ("0", "false"), "hidden row")
    cells = {}
    for c in row.findall("{*}c"):
        address = re.fullmatch(r"([A-Z]+)" + str(n), c.get("r", ""))
        require(address and address[1] not in cells, "ambiguous cell address")
        cells[address[1]] = value(c, strings)
    return cells


def distribution(cells, label, table):
    require(cells["A"] and cells["B"].isdecimal(), "invalid component or count")
    count = int(cells["B"])
    amounts = [cells[c] for c in "CDEFGHIJ"]
    if count == 0:
        require(not any(amounts), "amounts without recipients")
        dollars = [None] * 8
    else:
        require(all(re.fullmatch(r"\d+(?:\.\d+)?(?:E[+-]?\d{1,2})?", x) for x in amounts), "invalid amount")
        # Excel stores floating-point artefacts beyond 15 significant digits.
        values = [Decimal(format(float(v), ".15g")) for v in amounts]
        require(values[:-1] == sorted(values[:-1]) and values[0] <= values[-1] <= values[-2] < 10**10,
                "inconsistent distribution")
        dollars = [int(v.to_integral_value(rounding=ROUND_HALF_UP)) for v in values]
    return dict(level=label, component=cells["A"], employees=count, table=table,
                **dict(zip(METRICS, dollars)))


def read_table(sheet, strings, year, level, table):
    require(not any(c.get("hidden") in ("true", "1") for c in sheet.findall("{*}cols/{*}col")),
            "hidden columns")
    rows = sheet.findall("{*}sheetData/{*}row")
    index = {r.attrib["r"]: r for r in rows}
    require(len(rows) == len(index), "repeated row numbers")
    require(read_row(index["1"], 1, strings)["A"] ==
            f"Table {table}: Remuneration findings by classification, {year}", "changed title")
    require(read_row(index["2"], 2, strings)["A"] == level, "classification mismatch")
    header = read_row(index["4"], 4, strings)
    require([header[c] for c in "BCDEFGHIJ"] == HEADERS, "changed columns")
    results, skipped = [], []
    populated = [int(n) for n, r in index.items() if int(n) >= 5 and r.find(".//{*}v") is not None]
    require(populated and max(populated) < 1000, "unexpected component range")
    for number in sorted(set(range(5, max(populated)+1)) - set(populated)):
        skipped.append(f"{level} missing row {number}")
    for num, row in index.items():
        if int(num) < 5 or row.find(".//{*}v") is None:
            continue
        name = f"row {num}"
        try:
            cells = read_row(row, int(num), strings)
            name = cells.get("A") or name
            results.append(distribution(cells, level, table))
        except (ValueError, KeyError) as exc:
            skipped.append(f"{level} {name} ({exc})")
    counts = Counter(r["component"].casefold() for r in results)
    valid = []
    for r in results:
        if counts[r["component"].casefold()] != 1:
            skipped.append(f"{level} duplicate {r['component']}")
        else:
            valid.append(r)
    if not skipped and not {"base salary", "total remuneration package (trp)", "total reward (tr)",
                            "tr + allowances"}.issubset(counts):
        skipped.append(f"{level} incomplete core components")
    require(valid, "no readable components")
    return valid, skipped


def parse(blob, year):
    rows, skipped = [], []
    with zipfile.ZipFile(BytesIO(blob)) as archive:
        members = archive.infolist()
        require(len(members) <= 400 and len(set(archive.namelist())) == len(members)
                and sum(m.file_size for m in members) < 30000000, "unexpected workbook size or members")
        book = ET.fromstring(archive.read("xl/workbook.xml"))
        rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        strings = ["".join(t.text or "" for t in s.iterfind(".//{*}t"))
                   for s in ET.fromstring(archive.read("xl/sharedStrings.xml")).findall("{*}si")]
        tabs = book.findall("{*}sheets/{*}sheet")
        for level in LEVELS:
            suffix = "Grad" if level == "Graduate" else level.replace(" ", "")
            try:
                tab, = [s for s in tabs if re.fullmatch(r"Table \d+ - " + suffix, s.get("name", ""))]
                require(tab.get("state", "visible") == "visible", "hidden sheet")
                table = int(tab.get("name").split()[1])
                rel = tab.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
                path, = [r.get("Target", "") for r in rels if r.get("Id") == rel]
                require(re.fullmatch(r"worksheets/sheet\d+\.xml", path), "unrecognised worksheet path")
                sheet = ET.fromstring(archive.read("xl/" + path))
                items, bad = read_table(sheet, strings, year, level, table)
                rows.extend(items)
                skipped.extend(bad)
            except (ValueError, KeyError, ET.ParseError) as exc:
                skipped.append(f"{level} table ({exc})")
    require(rows, "no readable classifications. " + skipped[0] if skipped else "empty workbook")
    return rows, dict(total_components=len(rows), classifications=len(LEVELS), paging_complete=True,
                      partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))


def run(argv):
    meta = provenance(INDEX, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--level", help=", ".join(LEVELS))
    parser.add_argument("--component", default="Base Salary", help="component name substring, or all")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        level = key(args.level) if args.level is not None else None
        if level is not None and level not in {key(x) for x in LEVELS}:
            raise ValueError("Choose a classification from " + ", ".join(LEVELS))
        component = args.component.strip().casefold()
        if not component:
            raise ValueError("Enter part of a component name")
    except ValueError as exc:
        return error_envelope(2, str(exc), meta)
    try:
        year = discover(meta, datetime.now(timezone.utc).date())
        blob, _, _ = nzfetch.fetch_bytes(meta["source_url"], allowed_hosts={HOST}, timeout=18, max_bytes=5000000)
        rows, fields = parse(blob, year)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, ET.ParseError, OverflowError, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        return error_envelope(6, f"Unverified APS report: {exc}", meta)
    selected = [r for r in rows if (not level or key(r["level"]) == level)
                and (component == "all" or component in r["component"].casefold())]
    meta.update(fields, returned=len(selected))
    if not selected:
        message = "No matching verified component"
        if fields["partial"]:
            message += ". Partial data, check skipped records"
        return error_envelope(2, message, meta)
    return result_envelope(selected, meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(m["publisher"], m["licence"], m["source_url"], NOTE, sep="\n")
        print("Snapshot", m["latest_data"], "• Published", m["published"], "• Retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total_components"], "verified component rows in one workbook")
        if m["stale_warning"]:
            print(m["stale_warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], sep="\n")
        for r in data["results"]:
            print(f"Table {r['table']} • {r['level']} • {r['component']} • {r['employees']} employees")
            if r["employees"]:
                print("  " + " • ".join(f"{k} {r[k]:,}" for k in METRICS))
            else:
                print("  No amounts reported")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
