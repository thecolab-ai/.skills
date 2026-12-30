#!/usr/bin/env python3
"""Read the Ministry's annual Export Education Levy Region and Citizenship tables."""
import argparse
import html
import unicodedata
from datetime import date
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
import nztime  # noqa: E402

HOST = "www.educationcounts.govt.nz"
PAGE = "https://" + HOST + "/statistics/international-students-in-new-zealand"
OWNER = "Ministry of Education"
RIGHTS = "Crown copyright © Ministry of Education, CC BY 4.0 with exclusions. Reformatted."
NOTE = ("International fee-paying students under the Export Education Levy. School location or tertiary "
        "delivery site. Extramural includes offshore students. Counts rounded to nearest five per source. "
        "Students can occur in multiple regions or subsectors. Use published totals including unknowns. "
        "Unfunded collection changed in 2018 and 2019, limiting comparisons.")
COLUMNS = "FGHIJKLMNOPQRSTUVWX"
# Region sheet uses separate rows for some labels within a multi-year group.
GOV = "Government-funded providers"
OTHER = "Non-government funded providers"
PTE = "Private training establishments"
GROUPS = (
    ("Schools", "Primary/Intermediate"),
    ("Schools", "Secondary/Composite/Special"),
    ("Schools", "Total Schools"),
    (GOV, "Universities"),
    (GOV, "Polytechnics"),
    (GOV, "Wānanga"),
    (GOV, PTE),
    (GOV, "Total government-funded providers"),
    (OTHER, PTE),
    (OTHER, "Subsidiary providers"),
    ("All sectors", "Total across all sectors"),
)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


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


def release(page, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if (not page.rstrip().endswith("</html>")
            or page.count("Export-Education-Levy-full-year-statistics-") != 1):
        raise ValueError("Incomplete or ambiguous download page")
    stamp, = re.findall(r'name="NZGLS.Date.Modified" content="([\d-]+)"', page)
    modified = date.fromisoformat(stamp)
    (link, year), = re.findall(r'href="(' + re.escape(PAGE) +
                               r'/Export-Education-Levy-full-year-statistics-(\d{4})\.xlsx)"[^>]*>'
                               r'Export Education Levy: Full-year statistics \2</a>', page)
    end = date(int(year), 12, 31)
    if not end <= modified <= today:
        raise ValueError("Future or inconsistent annual release")
    Listing().verify(page, link)
    return link, end.year, stamp


def worksheet(raw, name="Region"):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        def xml(path):
            path = "xl/" + path
            if z.namelist().count(path) != 1 or z.getinfo(path).file_size > 2_000_000:
                raise ValueError("Missing or oversized workbook part")
            return ET.fromstring(z.read(path))

        sheet, = [s for s in xml("workbook.xml").findall(".//{*}sheet")
                  if s.get("name") == name and s.get("state", "visible") == "visible"]
        rid = sheet.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        target, = [r.get("Target", "") for r in xml("_rels/workbook.xml.rels") if r.get("Id") == rid]
        if not rid or not re.fullmatch(r"worksheets/sheet[0-9]+\.xml", target):
            raise ValueError("Invalid sheet reference")
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t")).strip() for s in xml("sharedStrings.xml")]
        tab = xml(target)
    if any(c.get("hidden") in ("1", "true") for c in tab.findall(".//{*}col")):
        raise ValueError("Hidden columns")
    rows = {}
    for line in tab.findall(".//{*}sheetData/{*}row"):
        n = int(line.get("r", ""))
        if n in rows:
            raise ValueError("Repeated row")
        row = rows[n] = {}
        if line.get("hidden") in ("1", "true"):
            continue
        for c in line.findall("{*}c"):
            value = c.findtext("{*}v")
            if not value:
                continue
            key = c.get("r", "")
            col = key.rstrip("0123456789")
            if key != col + str(n) or col in row or not re.fullmatch("[A-Z]+", col):
                raise ValueError("Misaligned cells")
            if c.get("t") == "s" and value.isdigit() and int(value) < len(strings):
                row[col] = strings[int(value)]
            elif c.get("t", "n") == "n" and re.fullmatch("[0-9]{1,8}", value):
                row[col] = int(value)
            else:
                row[col] = None
    return rows


def select(rows, latest, year, region):
    title = rows[2]["B"]
    match = re.fullmatch(r"International fee-paying students by region and sector, (\d{4})-" + str(latest),
                         str(title))
    headers = rows[4]
    names = [headers[c] for c in COLUMNS]
    if (not match or [headers[c] for c in "BCE"] != ["Education Sector", "Provider Type", "Year"]
            or set(headers) != set("BCE" + COLUMNS) or names[-3:] != ["Extramural", "Unknown", "Total"]
            or len(set(names)) != len(names) or not all(str(n).endswith(" Region") for n in names[:-3])):
        raise ValueError("Changed regional columns or units")
    start = int(match[1])
    width = latest - start + 1
    end = 5 + width * len(GROUPS)
    if width < 2 or rows[end+3].get("B") != "Notes" or any(rows.get(i) for i in range(end, end+3)):
        raise ValueError("Changed group boundaries")
    if not start <= year <= latest:
        raise Invalid(f"Choose a year from {start} through {latest}")
    target = plain(region)
    if target.removesuffix(" region") == "manawatu whanganui":
        target = "manawatu wanganui"
    columns = {c: headers[c] for c in COLUMNS if region is None or
               target in (plain(headers[c]), plain(headers[c].removesuffix(" Region")))}
    if not columns:
        raise Invalid("Choose a region from " + ", ".join(names))
    results, skipped, warnings = [], [], []
    # Sector headings appear only once. Don't carry an unverified heading into later groups.
    sectors = {rows.get(5, {}).get("B"), rows.get(5 + 3 * width, {}).get("C"),
               rows.get(5 + 8 * width, {}).get("C"), "All sectors"}
    for i, (sector, provider) in enumerate(GROUPS):
        first = 5 + i * width
        labels = [rows.get(j, {}).get(c) for j in range(first, first + width) for c in "BCD"
                  if c in rows.get(j, {})]
        expected = {0: [sector, provider], 3: ["Tertiary education", sector, "organisations", provider],
                    8: [sector, provider]}.get(i, [provider])
        row = rows.get(first + year - start, {})
        for col, name in columns.items():
            item = dict(region=name, sector=sector, provider_type=provider, year=year)
            value = row.get(col)
            if sector not in sectors or labels != expected or row.get("E") != year or not isinstance(value, int):
                skipped.append(dict(**item, reason="Unverified provider label, year or count"))
                continue
            if value % 5:
                warnings.append(dict(**item, reason="Published count conflicts with rounding note"))
            results.append(dict(**item, students=value))
    if not results:
        raise ValueError("No verifiable counts for this selection")
    return results, skipped, warnings


def country_key(label):
    key = plain(label)
    return {"china, the peoples republic of": "china", "china, peoples republic of": "china",
            "korea, republic of (south)": "south korea", "viet nam": "vietnam",
            "usa": "united states of america", "united states": "united states of america"}.get(key, key)


def citizenship(rows, latest, year, query):
    header = rows[5]
    match = re.fullmatch(r"Selected citizenship by education sector (\d{4})-" + str(latest), str(rows[3]["B"]))
    if not match or header.get("B") != "Sector" or header.get("C") != "Citizenship":
        raise ValueError("Changed citizenship table")
    start = int(match[1])
    years = {chr(ord("D") + i): y for i, y in enumerate(range(start, latest + 1))}
    if not years or {k: v for k, v in header.items() if k not in ("B", "C")} != years:
        raise ValueError("Changed citizenship years")
    if not start <= year <= latest:
        raise Invalid(f"Choose a citizenship year from {start} through {latest}")
    col = next(c for c, value in years.items() if value == year)
    notes, = [n for n, row in rows.items() if row.get("B") == "Notes"]
    results, skipped, warnings = [], [], []
    # Each block starts with a sector and ends with its own all-students row.
    # An unreadable heading affects only this block.
    groups = []
    at_start = True
    for n in range(6, notes - 1):
        row = rows.get(n, {})
        if at_start:
            sector = row.get("B")
            if sector and sector in groups:
                raise ValueError(f"Repeated sector at row {n}")
            groups.append(sector)
            seen = set()
        elif "B" in row:
            raise ValueError(f"Missing citizenship subtotal before row {n}")
        country = row.get("C")
        item = dict(sector=sector, citizenship=country, year=year)
        at_start = country == "All international students"
        if not isinstance(country, str) or not plain(country):
            skipped.append(dict(**item, row=n, reason="Missing citizenship label"))
            continue
        key = country_key(country)
        if key in seen:
            raise ValueError(f"Repeated citizenship within sector at row {n}")
        seen.add(key)
        if country_key(query) != key:
            continue
        value = row.get(col)
        if not isinstance(sector, str) or not sector or not isinstance(value, int):
            skipped.append(dict(**item, row=n, reason="Unverified sector or count"))
            continue
        if value % 5:
            warnings.append(dict(**item, reason="Published count conflicts with rounding note"))
        results.append(dict(**item, students=value))
    if not at_start or len(groups) != 9 or rows.get(notes - 1):
        raise ValueError("Incomplete citizenship groups")
    if not results:
        if skipped:
            raise ValueError("Cannot verify requested citizenship")
        raise Invalid("Citizenship absent from this selected list. Unlisted counts are unknown.")
    return results, skipped, warnings


def download(url, **options):
    body, _, final_url = nzfetch.fetch_bytes(url, **options)
    if final_url != url:
        raise ValueError("Unexpected redirect from published source")
    return body


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument("--citizenship", help="Selected citizenship by sector, e.g. China or South Korea")
    filters.add_argument("--region", help="Exact region name, optionally omit Region")
    parser.add_argument("--year", type=int, help="Full year, default latest")
    parser.add_argument("--json", action="store_true")
    meta = provenance(PAGE, OWNER, licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        if args.region is not None and not plain(args.region):
            raise Invalid("Supply a nonblank region")
        if args.citizenship is not None and not plain(args.citizenship):
            raise Invalid("Supply a nonblank citizenship")
        page = download(PAGE, allowed_hosts={HOST}, timeout=30, max_bytes=500_000).decode("utf-8")
        today = nztime.now().date()
        link, latest, modified = release(page, today)
        year = latest if args.year is None else args.year
        raw = download(link, allowed_hosts={HOST}, timeout=30, max_bytes=2_000_000)
        if args.citizenship is None:
            rows, skipped, warnings = select(worksheet(raw), latest, year, args.region)
            note = NOTE
        else:
            rows, skipped, warnings = citizenship(worksheet(raw, "Citizenship"), latest, year, args.citizenship)
            note = ("International fee-paying students. Only selected citizenships are listed per sector. "
                    "Missing combinations are unknown. Counts rounded to nearest five. Sectors overlap and "
                    "include subtotals. Do not sum. Unfunded collection changed in 2018 and 2019.")
        meta = provenance(link, OWNER, licence=RIGHTS, latest_data=str(latest))
        meta.update(dataset=PAGE, page_updated=modified, year=year, total=len(rows)+len(skipped),
                    returned=len(rows), paging_complete=True, partial=bool(skipped or warnings),
                    skipped_count=len(skipped), skipped=skipped, warnings=warnings, note=note)
        if (today - date(latest, 12, 31)).days > 640:
            meta["note"] += " Latest annual period ended over 640 days ago. Data may be stale."
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, ET.ParseError, zipfile.BadZipFile, zlib.error, RuntimeError, EOFError) as exc:
        return error_envelope(6, f"Cannot verify Export Education Levy table: {exc}", meta)


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(result.get("error", {}).get("code", 0))
