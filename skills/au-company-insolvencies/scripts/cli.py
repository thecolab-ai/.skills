#!/usr/bin/env python3
"""Read monthly company counts from ASIC Series 1, table 1.4.2."""
import html
import unicodedata
import argparse
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
import io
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

SOURCE = "https://www.asic.gov.au/about-asic/corporate-publications/statistics/insolvency-statistics"
OWNER = "Australian Securities and Investments Commission"
LICENCE = "© Australian Securities & Investments Commission. Check reuse permission."
STATES = {"AU": "Australia", "NSW": "New South Wales", "VIC": "Victoria", "QLD": "Queensland",
          "SA": "South Australia", "WA": "Western Australia", "TAS": "Tasmania",
          "NT": "Northern Territory", "ACT": "Australian Capital Territory"}
COLUMNS = list("GHIJKLMNOPQRSTUVWXYZ") + ["AA"]
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
NOTE = ("Series 1 counts companies first entering external administration or having a controller appointed. "
        "Principal place of business. Recent figures may be provisional. Finalised months exclude later corrections. "
        "See Contents for special events including related companies in August 2026.")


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


def state_code(value):
    key = plain(value)
    for code, name in STATES.items():
        if key in (code.casefold(), plain(name)):
            return code
    raise Invalid("Use an Australian state or territory name, abbreviation or AU")


def industry_key(value):
    return plain(html.unescape(value).replace("&", " and ").replace(",", " "))


def parse(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest available including partial months")
    parser.add_argument("--state", type=state_code, default="AU", help="full name or abbreviation (default AU)")
    parser.add_argument("--industry", help="full or short table heading, ignoring case")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.month is not None and not re.fullmatch("20[0-9]{2}-(0[1-9]|1[0-2])", args.month):
        raise Invalid("Use YYYY-MM")
    if args.industry is not None and not plain(args.industry):
        raise Invalid("Use a nonblank industry")
    return args


def discover(page, today):
    pattern = (r'href="(https://download\.asic\.gov\.au/media/[a-z0-9-]+/asic-insolvency-statistics-'
               r'series-1-and-series-2-published-([0-9]{1,2}-[a-z]+-[0-9]{4})\.xlsx)"')
    (url, stamp), = re.findall(pattern, page)
    released = datetime.strptime(stamp, "%d-%B-%Y").date()
    if "</html>" not in page or (today - released).days < -1:
        raise ValueError("Incomplete listing or future weekly edition")
    return url, released


def serial(value):
    if not re.fullmatch("[0-9]{5}", value):
        raise ValueError("Invalid date")
    return date(1899, 12, 30) + timedelta(days=int(value))


def provisional_styles(book):
    """Recognise only the observed blue theme and explicit unshaded fills."""
    if not {"xl/styles.xml", "xl/theme/theme1.xml"} <= set(book.namelist()):
        return {}
    theme = ET.fromstring(book.read("xl/theme/theme1.xml"))
    blue = theme.find(".//{*}clrScheme/{*}accent1/{*}srgbClr")
    if blue is None or blue.get("val") != "4F81BD":
        return {}
    styles = ET.fromstring(book.read("xl/styles.xml"))
    fills = styles.findall("./{*}fills/{*}fill")
    flags = {}
    for i, style in enumerate(styles.findall("./{*}cellXfs/{*}xf")):
        fill_id = style.get("fillId", "")
        if not fill_id.isdecimal() or int(fill_id) >= len(fills):
            continue
        pattern = fills[int(fill_id)].find("{*}patternFill")
        if pattern is None:
            continue
        colour = pattern.find("{*}fgColor")
        if pattern.get("patternType") == "none":
            flags[str(i)] = False
        elif (pattern.get("patternType") == "solid" and colour is not None
              and colour.get("theme") == "4" and style.get("applyFill") == "1"
              and colour.get("tint", "0") in ("0", "0.59999389629810485")):
            flags[str(i)] = True
    return flags


def worksheet(book, index, strings, row_styles=None):
    sheet = ET.fromstring(book.read(f"xl/worksheets/sheet{index}.xml"))
    result = {}
    for row in sheet.findall("./{*}sheetData/{*}row"):
        n = int(row.attrib["r"])
        if n in result:
            raise ValueError("Repeated row")
        result[n] = {}
        for cell in row.findall("{*}c"):
            raw = cell.findtext("{*}v")
            if raw is None:
                continue
            col, = re.findall(r"^([A-Z]+)" + str(n) + "$", cell.attrib["r"])
            if col in result[n]:
                raise ValueError("Duplicate column")
            count_cell = row_styles is not None and n > 11 and col in COLUMNS
            if count_cell:
                row_styles.setdefault(n, []).append(cell.get("s"))
            if cell.get("t") == "s" and raw.isdigit() and int(raw) < len(strings):
                raw = strings[int(raw)]
            elif cell.get("t", "n") not in ("n", "str"):
                if not count_cell:
                    raise ValueError("Changed cell type")
                raw = ""
            result[n][col] = " ".join(raw.split())
    return result


def workbook(data, released):
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        if (len(book.namelist()) != len(set(book.namelist()))
                or sum(p.file_size for p in book.infolist()) > 180_000_000):
            raise ValueError("Duplicate or oversized workbook parts")
        doc = ET.fromstring(book.read("xl/workbook.xml"))
        sheets = doc.findall(".//{*}sheet")
        if sheets[0].get("name") != "Contents" or sheets[10].get("name") != "1.4.2":
            raise ValueError("Changed workbook layout")
        strings = ["".join(t.itertext()) for t in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        index = worksheet(book, 1, strings)
        row_styles = {}
        table = worksheet(book, 11, strings, row_styles)
        flags = provisional_styles(book) if "Blue shading indicates figures are provisional" in table[3].get("W", "") else {}
        provisional = {n: flags[styles[0]] for n, styles in row_styles.items()
                       if len(styles) == len(COLUMNS) and len(set(styles)) == 1 and styles[0] in flags}
    if (index[4]["B"] != "Released:" or index[5]["B"] != "Data to:"
            or serial(index[4]["C"]) != released or serial(table[3]["C"]) != released
            or not table[5]["B"].startswith("Table 1.4.2:") or table[8].get("C") != "Yes"
            or table[8]["B"] != "Series 1 (companies entering)"):
        raise ValueError("Changed edition or series filter")
    through = serial(index[5]["C"])
    if released < through:
        raise ValueError("Check workbook coverage date")
    return through, table, provisional


def check_total(parts, total):
    # A missing count cannot be assumed zero or reconstructed by subtraction.
    known = sum(v for v in parts if v is not None)
    if total is not None and (known > total or (None not in parts and known != total)):
        raise ValueError("Counts do not match published total")


def select(table, month, state, industry):
    header = table[11]
    labels = [header[c] for c in COLUMNS]
    if (header["C"] != "Period (calendar year)" or header["E"] != "Period (month)"
            or header["F"] != "Principal place of business (state or territory)"
            or labels[-2:] != ["Unknown", "Total"] or labels[4] != "Construction"
            or not all(labels) or len(set(labels)) != len(labels)
            or set(header) != set("BCDEF").union(COLUMNS)):
        raise ValueError("Changed industry table")
    year, m = month.split("-")
    label = MONTHS[int(m) - 1]
    places, skipped = {}, []
    unlabelled = []
    for n, row in table.items():
        if n <= 11 or row.get("C") != year or row.get("E") not in (label, label + " Total"):
            continue
        place = row.get("F") if row["E"] == label else "Australia"
        unknown = row["E"] == label and (place not in STATES.values() or place == "Australia")
        values = []
        for col, heading in zip(COLUMNS, labels):
            raw = row.get(col, "")
            if re.fullmatch("[0-9]{1,8}", raw):
                values.append(int(raw))
            else:
                if not unknown:
                    skipped.append(f"{col}{n} {place} {heading}")
                values.append(None)
        check_total(values[:-1], values[-1])
        if unknown:
            # The counts still contribute to the national row, even without a usable label.
            unlabelled.append(values)
            skipped.append(f"row {n} ({place or 'missing region'})")
            continue
        if place in places or ("F" in row) != (place != "Australia"):
            raise ValueError("Duplicate or ambiguous region")
        places[place] = (n, values)
    total = places["Australia"][1]
    if len(places) < 2:
        raise ValueError("No state rows")
    for i, count in enumerate(total):
        parts = [v[i] for k, (_, v) in places.items() if k != "Australia"]
        parts.extend(v[i] for v in unlabelled)
        check_total(parts, count)
    if state not in places and unlabelled:
        raise ValueError("Cannot verify state because of an unreadable region")
    if state not in places:
        raise Invalid("No row published for this state and month. Count unknown.")
    n, values = places[state]
    columns = range(len(labels) - 1)
    if industry is not None:
        key = industry_key(industry)
        short = table.get(7, {})
        columns = [i for i in columns if key and key in
                   (industry_key(labels[i]), industry_key(short.get(COLUMNS[i], "")))]
        if len(columns) != 1:
            raise Invalid("No unique industry match. Omit --industry to list headings.")
    rows = [dict(industry=labels[i], companies=values[i]) for i in columns if values[i] is not None]
    if not rows:
        raise ValueError(f"No verifiable counts for selection in row {n}")
    return n, values[-1], rows, skipped


def run(argv):
    url = SOURCE
    try:
        args = parse(argv)
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.asic.gov.au"}, timeout=20, max_bytes=2_000_000)
        if final.removesuffix("/") != url:
            raise ValueError("Unexpected ASIC listing redirect")
        page = raw.decode("utf-8")
        today = datetime.now(timezone.utc).date()
        url, released = discover(page, today)
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"download.asic.gov.au"}, timeout=40, max_bytes=30_000_000)
        if final != url:
            raise ValueError("Unexpected workbook redirect")
        through, table, provisional = workbook(body, released)
        latest = through.isoformat()[:7]
        month = args.month or latest
        if not "2021-07" <= month <= latest:
            raise Invalid(f"Use a month from 2021-07 to {latest}")
        state = STATES[args.state]
        n, total, rows, skipped = select(table, month, state, args.industry)
        partial = month == latest and through.day < monthrange(through.year, through.month)[1]
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=through.isoformat())
        meta.update(source_page=SOURCE, released=released.isoformat(), table="1.4.2", sheet_row=n,
                    month=month, partial_month=partial, principal_place=state, all_industries_companies=total,
                    returned=len(rows), paging_finished=True, note=NOTE, provisional=provisional.get(n))
        if skipped:
            meta.update(skipped_count=len(skipped), skipped=skipped)
            meta["note"] += (f" Skipped {len(skipped)} unreadable entries ({', '.join(skipped)}). "
                             "Missing counts limit the checks on totals.")
        if (today - released).days > 28 or (released - through).days > 28:
            meta["note"] += " Stale weekly edition or data cut-off. Check the release and coverage dates."
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER, licence=LICENCE))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER, licence=LICENCE), retry_after=exc.retry_after)
    except (ValueError, TypeError, LookupError, AttributeError, ET.ParseError,
            zipfile.BadZipFile, zlib.error, RuntimeError, EOFError) as exc:
        return error_envelope(6, f"Cannot verify ASIC workbook: {exc}", provenance(url, OWNER, licence=LICENCE))


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        m = result["meta"]
        print(LICENCE, m["source_url"])
        print("Released {released} | data through {latest_data} | retrieved {retrieved_at}".format(**m))
        total = m["all_industries_companies"]
        print(m["month"], "(partial)" if m["partial_month"] else "", m["principal_place"],
              "| all industries", total if total is not None else "unknown", "| rows returned", m["returned"])
        if m["provisional"] is not None:
            print("Provisional" if m["provisional"] else "No provisional shading")
        print(m["note"])
        for row in result["results"]:
            print(row["industry"], row["companies"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
