#!/usr/bin/env python3
"""Read one month of Australian employer recruitment survey percentages."""
import argparse
from datetime import date, datetime, timezone
from html.parser import HTMLParser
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

HOST = "www.jobsandskills.gov.au"
INDEX = "https://" + HOST + "/data/recruitment-experiences-and-outlook-survey"
LICENCE = "© Commonwealth of Australia, CC BY 4.0 with exclusions"
BASIS = ("Weighted, not seasonally adjusted. Targets employers with 5+ staff, excludes many government bodies. "
         "Hiring difficulty covers the most recent recruitment round in the previous month. "
         "Recruitment includes current or previous month hiring activity. Outlook covers the next 3 months. "
         "* flags 50–124 responses. n.p. means unpublished, including 49 or fewer or no collection. "
         "See Information sheet for holiday volatility and survey exclusions.")
# Worksheet, indicator, header row, first month of monthly series.
TABLES = (
    ("1.1 Recruitment Rate (M)", "Recruitment rate", 6, date(2020, 6, 1)),
    ("3.1 Recruitment Difficulty (M)", "Recruitment difficulty", 7, date(2020, 8, 1)),
    ("4.1 Expected Increase (M)", "Employers expecting to increase staff numbers over the next 3 months",
     6, date(2020, 4, 1)),
)
GROUPS = ["Australia", "Capital Cities", "Rest of State areas", "5 to 19 employees", "20 employees or more"]


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def months_since(month, start):
    return (month.year - start.year) * 12 + month.month - start.month


class ReleasePage(HTMLParser):
    """Only collect release markers from visible, complete elements."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.labels = []
        self.headings = []
        self.paths = []

    def handle_starttag(self, tag, attrs):
        if tag in "area base br col embed hr img input link meta param source track wbr".split():
            return
        attrs = dict(attrs)
        hidden = (tag in {"template", "script", "style", "del", "s", "strike", "noscript"}
                  or "hidden" in attrs or (attrs.get("aria-hidden") or "").lower() == "true"
                  or {"hidden", "d-none", "is-hidden"}.intersection((attrs.get("class") or "").split())
                  or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden|line-through", attrs.get("style") or "", re.I))
        self.stack.append((tag, attrs.get("href") or "", hidden, []))

    def handle_data(self, data):
        if not any(item[2] for item in self.stack):
            for tag, _, _, parts in self.stack:
                if tag in ("p", "h3", "a"):
                    parts.append(data)

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] != tag:
                continue
            _, path, _, parts = self.stack[i]
            del self.stack[i:]
            label = " ".join("".join(parts).split())
            if tag == "h3" and label.endswith(" overview:"):
                self.headings.append(label.removesuffix(" overview:"))
            elif tag == "p":
                self.labels.append(label)
            elif tag == "a" and label == "Download" and re.fullmatch(
                    r"/sites/default/files/20\d\d-\d\d/recruitment_insights_report_-_"
                    r"[a-z]+_20\d\d_data_file(?:_\d+)?\.xlsx", path):
                self.paths.append(path)
            return


def discover(page, today):
    markers = ReleasePage()
    markers.feed(page)
    markers.close()
    require(len(markers.headings) == 1 and "</html>" in page, "missing or ambiguous overview")
    title = markers.headings[0]
    latest = datetime.strptime(title, "%B %Y").date()
    paths = markers.paths
    slug = title.lower().replace(" ", "_")
    require(len(paths) == 1 and f"_{slug}_data_file" in paths[0] and latest <= today
            and markers.labels.count(f"Recruitment Insights Report - {title} data file") == 1,
            "unverified report month or missing visible download")
    return "https://" + HOST + paths[0], latest, title


def read_book(blob):
    with zipfile.ZipFile(BytesIO(blob)) as archive:
        files = archive.infolist()
        require(len(files) < 200 and len(set(archive.namelist())) == len(files)
                and sum(item.file_size for item in files) <= 30000000, "unexpected workbook members")
        book = ET.fromstring(archive.read("xl/workbook.xml"))
        require(all(p.get("date1904", "0") in ("false", "0") for p in book.findall("{*}workbookPr")),
                "changed date system")
        rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        strings = ["".join(t.text or "" for t in s.iterfind(".//{*}t")).strip()
                   for s in ET.fromstring(archive.read("xl/sharedStrings.xml")).findall("{*}si")]
        sheets = {}
        for name, *_ in TABLES:
            sheet, = [s for s in book.findall("{*}sheets/{*}sheet") if s.get("name") == name]
            require(sheet.get("state", "visible") == "visible", "hidden sheet")
            rel = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
            target, = [r.get("Target", "") for r in rels if r.get("Id") == rel]
            require(re.fullmatch(r"worksheets/sheet\d+\.xml", target), "unknown worksheet target")
            xml = ET.fromstring(archive.read("xl/" + target))
            require(all(c.get("hidden", "0") in ("false", "0") for c in xml.findall("{*}cols/{*}col")),
                    "hidden columns")
            rows = xml.findall("{*}sheetData/{*}row")
            sheets[name] = {int(row.attrib["r"]): row for row in rows}
            require(len(rows) == len(sheets[name]), "duplicate worksheet row")
    return sheets, strings


def value(rows, strings, column, number):
    row = rows[number]
    require(row.get("hidden", "0") in ("false", "0"), "hidden row")
    cell, = row.findall(f"{{*}}c[@r='{column}{number}']")
    if column == "A" and number == 1 and cell.findtext("{*}f") == "Information!A2" and cell.get("t") == "str":
        return cell.findtext("{*}v", "")
    require(cell.find("{*}f") is None, "unexpected formula")
    raw = cell.findtext("{*}v", "")
    if cell.get("t") == "s":
        require(raw.isdecimal() and int(raw) < len(strings), "bad string reference")
        return strings[int(raw)]
    require(cell.get("t", "n") == "n", "bad cell type")
    return raw


def percentage(raw):
    if raw == "n.p.":
        return None
    if re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]+)?%\*?", raw):
        pct = float(raw.rstrip("*%"))
    else:
        require(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]+)?", raw), "unknown rate")
        pct = float(raw) * 100
    require(0 <= pct <= 100, "rate outside 0–100%")
    return round(pct, 8)


def select(book, title, month):
    sheets, strings = book
    results, skipped = [], []
    for name, indicator, header, first in TABLES:
        if month < first:
            continue
        rows = sheets[name]

        def cell(col, num):
            return value(rows, strings, col, num)

        base = "All recruiting employers" if header == 7 else "All employers"
        require(cell("A", 1) == "Recruitment Experiences and Outlook Survey - " + title
                and cell("A", 2) == indicator and cell("A", header) == "Month" and cell("B", header) == base
                and cell("C", 5) == "Region type" and cell("E", 5) == "Business size"
                and [cell(c, 6) for c in "CDEF"] == GROUPS[1:], f"changed release or columns in {name}")
        # Independently check the expected row against the Excel date before reading any values.
        n = header + 1 + months_since(month, first)
        try:
            require(cell("A", n) == str((month - date(1899, 12, 30)).days), "unexpected month")
        except (ValueError, KeyError):
            skipped.extend(f"{name} {group} (missing or invalid month at A{n})" for group in GROUPS)
            continue
        for col, group in zip("BCDEF", GROUPS):
            try:
                raw = cell(col, n)
                pct = percentage(raw)
            except (ValueError, KeyError):
                skipped.append(f"{name} {group} (invalid {col}{n})")
                continue
            results.append(dict(month=month.strftime("%Y-%m"), indicator=indicator, group=group, base=base,
                                percent=pct, small_sample=raw.endswith("*"), not_published=pct is None))
    return results, skipped


def run(argv):
    meta = provenance(INDEX, "Jobs and Skills Australia", licence=LICENCE)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", metavar="YYYY-MM", help="survey month, defaults to latest")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", args.month):
            raise Invalid("Use YYYY-MM for the survey month")
        page = nzfetch.fetch_text(INDEX, allowed_hosts={HOST}, timeout=15, max_bytes=2000000)
        today = datetime.now(timezone.utc).date()
        url, latest, title = discover(page, today)
        month = datetime.strptime(args.month, "%Y-%m").date() if args.month else latest
        meta.update(source_url=url, index_url=INDEX, latest_data=latest.strftime("%Y-%m"),
                    survey_month=month.strftime("%Y-%m"), basis=BASIS,
                    attribution=f"Jobs and Skills Australia, Recruitment Insights Report, {title} data file.",
                    stale_warning="Latest survey month over two months old" if months_since(today, latest) > 2 else None)
        if not date(2020, 4, 1) <= month <= latest:
            raise Invalid("No matching survey month from 2020-04 through " + meta["latest_data"])
        blob, _, _ = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=25, max_bytes=5000000)
        results, skipped = select(read_book(blob), title, month)
        meta.update(total=len(results)+len(skipped), returned=len(results), skipped=skipped,
                    skipped_count=len(skipped), partial=bool(skipped), paging_complete=True)
        require(results, "no verified cells for " + meta["survey_month"])
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, ET.ParseError, OverflowError, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        return error_envelope(6, f"Unverified recruitment survey data ({exc})", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(m["attribution"], LICENCE, "Retrieved " + m["retrieved_at"], m["source_url"], BASIS, sep="\n")
        print(m["survey_month"], f"{m['returned']} of {m['total']} observations in one workbook")
        if m["stale_warning"]:
            print(m["stale_warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            rate = "n.p." if r["not_published"] else f"{r['percent']:g}%" + ("*" if r["small_sample"] else "")
            print(r["indicator"], r["base"], r["group"], rate, sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
