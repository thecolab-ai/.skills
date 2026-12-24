#!/usr/bin/env python3
"""Read ABS business counts, entries and exits by industry or state."""
import argparse
import io
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.abs.gov.au"
PATH = "/statistics/economy/business-indicators/counts-australian-businesses-including-entries-and-exits/"
PAGE = "https://" + HOST + PATH + "latest-release"
OWNER = "Australian Bureau of Statistics"
TERMS = "ABS CC BY 4.0 https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons"
NOTE = ("Actively trading businesses. Multi-location businesses are assigned to a single geography. "
        "Exits include cancellations and other exits. Blank rates are unknown.")
STATES = dict(NSW="New South Wales", VIC="Victoria", QLD="Queensland", SA="South Australia",
              WA="Western Australia", TAS="Tasmania", NT="Northern Territory", ACT="Australian Capital Territory",
              OTHER="Other Territories/Currently Unknown", AU="Australia")
INDUSTRIES = [
    "Agriculture, Forestry and Fishing", "Mining", "Manufacturing", "Electricity, Gas, Water and Waste Services",
    "Construction", "Wholesale Trade", "Retail Trade", "Accommodation and Food Services",
    "Transport, Postal and Warehousing", "Information Media and Telecommunications",
    "Financial and Insurance Services", "Rental, Hiring and Real Estate Services",
    "Professional, Scientific and Technical Services", "Administrative and Support Services",
    "Public Administration and Safety", "Education and Training", "Health Care and Social Assistance",
    "Arts and Recreation Services", "Other Services", "Currently Unknown", "All Industries",
]
HEADINGS = ["Operating at start of financial year", "Entries - Births", "Entries - Other", "Entries - Total",
            "Exits - Cancellations", "Exits - Other", "Exits - Total", "Operating at end of financial year",
            "Change", "Percentage change", "Entry rate", "Exit rate"]
FIELDS = ["opening", "births", "other_entries", "entries", "cancellations", "other_exits", "exits",
          "closing", "change", "change_percent", "entry_percent", "exit_percent"]
class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def release(page, today):
    (start, end), = re.findall(r'Reference period</div><div class="field__item">July (20\d\d) - June (20\d\d)</div>', page)
    stamp, = re.findall(r'Release date and time</div><div class="field__item">([\d/]+) 11:30am AE[DS]T</div>', page)
    released = datetime.strptime(stamp, "%d/%m/%Y").date()
    if (released > today or int(end) - int(start) != 4 or released.isoformat() < end + "-07-01"
            or "pager__item--next" in page or 'rel="next"' in page):
        raise ValueError("Inconsistent period, release date or paging")
    tag, = re.findall(r'<a href="[^"]+/8165DC01\.xlsx"[^>]*>', page)
    path = PATH + f"jul{start}-jun{end}/8165DC01.xlsx"
    if f'href="{path}"' not in tag or "Data cube 1:" not in tag:
        raise ValueError("Missing or unexpected Data cube 1 link")
    years = [f"{i}-{(i+1)%100:02d}" for i in range(int(start), int(end))]
    return "https://" + HOST + path, dict(release_page=PAGE, latest_data=years[-1], released=released.isoformat(),
                                          available_years=years, possibly_stale=today.isoformat() >= f"{int(end)+1}-09-01",
                                          scope=NOTE)


def sheet(raw, sheet_number):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        def read(name):
            if archive.getinfo(name).file_size > 4_000_000 or archive.namelist().count(name) != 1:
                raise ValueError("Unexpected workbook part")
            return ET.fromstring(archive.read(name))

        strings = ["".join(el.itertext()) for el in read("xl/sharedStrings.xml")]
        xml = read(f"xl/worksheets/sheet{sheet_number}.xml")
    rows = {}
    for row in xml.findall("{*}sheetData/{*}row"):
        index = int(row.attrib["r"])
        if index in rows:
            raise ValueError("Duplicate worksheet row")
        fields = {}
        for cell in row.findall("{*}c"):
            match = re.fullmatch(r"([A-Z]+)" + str(index), cell.attrib["r"])
            if not match or match[1] in fields:
                raise ValueError("Unexpected cell reference")
            col = match[1]
            value = cell.findtext("{*}v")
            if value is None:
                if cell.get("t", "n") != "n" or len(cell):
                    raise ValueError("Unexpected blank cell")
                continue
            if cell.get("t") == "s" and value.isdigit():
                value = strings[int(value)]
            elif cell.get("t", "n") != "n":
                raise ValueError("Unexpected cell type")
            fields[col] = " ".join(value.split())
        if fields:
            rows[index] = fields
    return rows


def record(cells, label, fields):
    if cells.get("A") != label:
        raise ValueError(f"Expected {label}")
    row = {"group": label}
    unknown = label.endswith("Currently Unknown")
    columns = "BCDEFGHIJKLMN"[:len(fields)]
    if set(cells) != set("A" + (columns[:-3] if unknown else columns)):
        raise ValueError(f"Unexpected columns for {label}")
    for col, field in zip(columns, fields, strict=True):
        if field.endswith("_percent"):
            if unknown:
                row[field] = None
                continue
            value = float(cells[col])
            if not (-100 <= value < 1000 and math.isclose(value, round(value, 1), abs_tol=1e-8, rel_tol=0)):
                raise ValueError("Invalid percentage")
            row[field] = f"{value:.1f}"
        else:
            if not re.fullmatch(r"-?\d+", cells[col]) or (cells[col].startswith("-") and field not in ("change", "net_movement")):
                raise ValueError("Invalid count")
            row[field] = int(cells[col])
    if (row["births"] + row["other_entries"] != row["entries"]
            or row["cancellations"] + row["other_exits"] != row["exits"]
            or row["entries"] - row["exits"] + row.get("net_movement", 0) != row["change"]
            or row["opening"] + row["change"] != row["closing"]):
        raise ValueError("Inconsistent business counts")
    return row


def parse(raw, info, mode, target):
    released = datetime.fromisoformat(info["released"])
    if sheet(raw, 1)[4]["A"] != "Released at 11:30am (Canberra time) " + released.strftime("%d %B %Y").lstrip("0"):
        raise ValueError("Workbook and release date disagree")
    state = mode == "state"
    rows = sheet(raw, 5 if state else 2)
    headings, fields = HEADINGS.copy(), FIELDS.copy()
    labels = list(STATES.values()) if state else INDUSTRIES
    if state:
        headings.insert(7, "Net movement of surviving businesses")
        fields.insert(7, "net_movement")
        title = "Table 4: Count of businesses, Australia, states and territories (a)"
    else:
        title = "Table 1: Counts of businesses, Australia: Industry division"
    years = info["available_years"]
    period = f"June {years[0][:4]} – June {int(years[-1][:4])+1}"
    cols = "BCDEFGHIJKLMN"[:len(fields)]
    if (rows[2]["A"] != title or not rows[3]["A"].endswith(", " + period)
            or rows[4] != dict(zip(cols, headings, strict=True))
            or rows[5] != dict(zip(cols, ["no."] * (len(fields) - 3) + ["%"] * 3, strict=True))):
        raise ValueError("Changed ABS table, reference period, column or unit")
    index = 6
    groups = {}
    for year in years:
        if rows[index] != {"A": year}:
            raise ValueError("Unexpected financial year")
        group = [record(rows[index + i], name, fields) for i, name in enumerate(labels, 1)]
        for field in fields[:-3]:
            if sum(item[field] for item in group[:-1]) != group[-1][field]:
                raise ValueError(f"Incomplete {year} {field} counts")
        groups[year] = group
        index += len(group) + 1
    if state and "only classified to a single geography" not in rows[index + 1]["A"]:
        raise ValueError("Geographical basis changed")
    if any(n >= index and set(r) != {"A"} for n, r in rows.items()):
        raise ValueError("Extra data after final year")
    return groups[target]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=["industry", "state"])
    parser.add_argument("--match", help="industry or state name fragment, or exact state code")
    parser.add_argument("--year", help="YYYY-YY, default latest financial year")
    parser.add_argument("--json", action="store_true")
    url = PAGE
    try:
        args = parser.parse_args(argv)
        term = (args.match or "").strip()
        if args.match is not None and not term:
            raise InputError("Supply a nonblank group filter")
        if args.mode == "state":
            term = STATES.get(term.upper(), term)
        if args.year and not re.fullmatch(r"20\d\d-\d\d", args.year):
            raise InputError("Supply a financial year YYYY-YY")
        page = nzfetch.fetch_text(PAGE, allowed_hosts={HOST}, timeout=12, max_bytes=2_000_000)
        url, info = release(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        target = args.year if args.year is not None else info["latest_data"]
        if target not in info["available_years"]:
            raise InputError("Choose a financial year from " + ", ".join(info["available_years"]))
        raw, _, _ = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
        rows = parse(raw, info, args.mode, target)
        if args.mode == "state" and term.casefold() in {name.casefold() for name in STATES.values()}:
            matches = [r for r in rows if term.casefold() == r["group"].casefold()]
        else:
            matches = [r for r in rows if term.casefold() in r["group"].casefold()]
        if not matches:
            raise InputError("No matching " + args.mode + " group")
        meta = dict(provenance(url, OWNER, licence=TERMS), **info, year=target, breakdown=args.mode,
                    total=len(rows), returned=len(matches), complete_table=True)
        return result_envelope(matches, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, KeyError, TypeError, IndexError, ET.ParseError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error, OverflowError) as exc:
        code, message = 6, f"Cannot verify ABS counts workbook: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("ABS business counts by {breakdown} | {year} | released {released} | {returned}/{total} groups".format(**info))
        print(NOTE)
        if info["possibly_stale"]:
            print("Possibly stale. Check for an updated annual release.")
        for row in data["results"]:
            print(("{group} | opening {opening} | entries {entries} (births {births}, other {other_entries})"
                   " | exits {exits} (cancellations {cancellations}, other {other_exits})").format(**row))
            if "net_movement" in row:
                print("  net movement of survivors", row["net_movement"])
            print("  closing {closing} | change {change}".format(**row), end=" | ")
            if row["change_percent"] is None:
                print("rates unknown")
            else:
                print("change {change_percent}% | entry {entry_percent}% | exit {exit_percent}%".format(**row))
        print("{source_url} | retrieved {retrieved_at}".format(**info))
        print(TERMS)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
