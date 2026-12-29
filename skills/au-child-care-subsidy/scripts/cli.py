#!/usr/bin/env python3
"""Look up Australian Child Care Subsidy rates and hourly caps."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.education.gov.au"
URL = f"https://{HOST}/early-childhood/providers/child-care-subsidy"
OWNER = "Australian Government Department of Education"
CREDIT = "© Commonwealth of Australia. CC BY 4.0 for covered material"
CARE = ["Centre Based Day Care", "Outside School Hours Care", "Family Day Care", "In Home Care (per family)"]
TABLES = {
    "standard": ["Family income", "Subsidy rate"],
    "younger": ["Family income", "Second and younger children subsidy rate"],
    "caps": ["Care type", "Hourly rate cap for children below school age", "Hourly rate cap for school-age children"],
}
BASIS = "It will apply to the hourly fee or the relevant hourly rate cap, whichever is lower."
YOUNGER = ("Families with more than one child aged 5 or under in care may get a higher subsidy for their "
           "second child and younger children. The ‘standard rate child’ is usually the eldest CCS eligible child "
           "aged 5 or under. The ‘higher rate child’ is the second and any younger children aged 5 or under. "
           "Siblings do not need to attend the same service to get the higher subsidy. "
           "The rates for each child are worked out using two separate income tests. "
           "In Home Care (IHC) sessions do not attract the higher subsidy. "
           "Children who are entitled to both the higher subsidy and Additional Child Care Subsidy (ACCS) "
           "will be paid the ACCS rate.")
TAPER = " The percentage decreases by 1% for every {} of income a family earns"
FORMATS = {
    "standard": [("Up to {}", "90%"),
                 ("More than {} to below {}", "Between 90% and 0%" + TAPER.format("$5,000")),
                 ("{} or more", "0%")],
    "younger": [("$0 to {}", "95%"),
                ("More than {} to below {}", "Decreasing from 95%" + TAPER.format("$3,000")),
                ("{} to below {}", "80%"),
                ("{} to below {}", "Decreasing from 80%" + TAPER.format("$3,000")),
                ("{} to below {}", "50%"),
                ("{} or more", "Higher CCS rates no longer apply, all children in the family will receive "
                               "the standard CCS rate")],
}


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


def schedule(value):
    aliases = {"ccs rates": "standard", "rates for second and younger children": "younger",
               "hourly rate caps": "caps"}
    key = plain(value)
    return aliases.get(key, key)


def cells(row, tag):
    if row.tag != "tr" or any(c.tag != tag or c.attrib for c in row):
        raise ValueError("Unexpected cells")
    return [" ".join(" ".join(c.itertext()).split()) for c in row]


def table(page, heading, columns):
    matches = re.findall(r"<h4>([^<]*)</h4>\s*(<table>.*?</table>)", page, re.S)
    fragment, = [body for title, body in matches if plain(title) == plain(heading)]
    root = ET.fromstring(fragment)
    if ([e.tag for e in root] != ["thead", "tbody"] or len(root[0]) != 1
            or cells(root[0][0], "th") != columns or any(r.tag != "tr" for r in root[1])
            or any(t.tag not in ("thead", "tr", "th", "p") for t in root[0].iter())):
        raise ValueError("Changed CCS layout")
    rows = []
    for row in root[1]:
        try:
            if any(t.tag not in ("tr", "td", "p") or t.attrib for t in row.iter()):
                raise ValueError("Unexpected row markup")
            rows.append(cells(row, "td"))
        except ValueError:
            # Preserve a readable first cell for identifying the skipped row only.
            rows.append([row[0].text] if len(row) and row[0].tag == "td" and row[0].text else [])
    return rows


def bands(rows, key, skipped):
    # The format at each position has meaning. Never shift a band to fill a gap.
    if len(rows) != len(FORMATS[key]):
        raise ValueError("Incomplete income schedule")
    bad = set()
    previous = None
    bounds = {}
    for i, (row, (pattern, expected)) in enumerate(zip(rows, FORMATS[key])):
        income = row[0] if row else ""
        amounts = re.findall(r"\$[1-9]\d{0,2}(?:,\d{3})+", income)
        if len(amounts) != pattern.count("{}") or pattern.format(*amounts) != income:
            bad.add(i)
            previous = None
            continue
        if previous and amounts[0] != previous:
            # Both rows rely on the same boundary. Do not choose one copy.
            bad.update((i - 1, i))
        bounds[i] = [int(amount[1:].replace(",", "")) for amount in amounts]
        if (len(row) != 2 or row[1] != expected
                or len(amounts) == 2 and bounds[i][0] >= bounds[i][1]):
            bad.add(i)
        previous = amounts[-1]
    # A rejected middle band must not leave overlapping rates on either side.
    remaining = [i for i in bounds if i not in bad]
    for left, right in zip(remaining, remaining[1:]):
        if right > left + 1 and bounds[left][-1] >= bounds[right][0]:
            raise ValueError("Inconsistent income schedule")
    skipped.extend(f"{key} row {i+1}" for i in sorted(bad))
    return [dict(table=key, family_income=row[0], subsidy_rate=row[1])
            for i, row in enumerate(rows) if i not in bad]


def caps(rows, skipped):
    result = []
    for care in CARE:
        positions = [i for i, r in enumerate(rows, 1) if r and r[0] == care]
        if not positions:
            skipped.append(care)
            continue
        if len(positions) > 1:
            skipped.extend(f"{care} row {i}" for i in positions)
            continue
        row = rows[positions[0] - 1]
        if len(row) != 3 or not all(re.fullmatch(r"\$[1-9]\d\.\d{2}", v) for v in row[1:]):
            skipped.append(care)
            continue
        result.append(dict(table="caps", care_type=care, below_school_age=row[1], school_age=row[2]))
    for i, row in enumerate(rows, 1):
        if not row or row[0] not in CARE:
            name = f" ({row[0]})" if row and row[0] else ""
            skipped.append(f"caps row {i}{name}")
    return result


def parse(page, today, selected):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->|<(script|style|template|del|s|strike)\b[^>]*>.*?</\1>", " ", page, flags=re.S | re.I)
    if ("</html>" not in page or BASIS not in page
            or re.search(r"""\brel\s*=\s*['"]?next\b|load more|\ufffd""", page, re.I)
            or re.search(r"<title\b[^>]*>[^<]*(?:unavailable|maintenance|error 50[0234]|"
                         r"bad gateway|gateway timeout|internal server error)", page, re.I)):
        raise ValueError("Incomplete or unexpected CCS page")
    stamp, = re.findall(r"Last modified on (\w+ \d{1,2} \w+ \d{4})", page)
    updated = datetime.strptime(stamp, "%A %d %B %Y").date()
    year = today.year if today.month >= 7 else today.year - 1
    if updated > today:
        raise ValueError("Missing or future modification date")
    period = f"{year}-{(year+1)%100:02d}"
    headings = {"standard": "CCS rates " + period,
                "younger": "Rates for second and younger children " + period,
                "caps": period.replace("-", "–") + " hourly rate caps"}
    records, skipped = [], []
    for key in selected:
        try:
            rows = table(page, headings[key], TABLES[key])
            if key == "younger":
                text = plain(re.sub("<[^>]+>", " ", page))
                if any(plain(s) not in text for s in YOUNGER.split(". ")):
                    raise ValueError("Changed younger child rules")
            records.extend(caps(rows, skipped) if key == "caps" else bands(rows, key, skipped))
        except (ValueError, ET.ParseError):
            skipped.append(key)
    if not records:
        raise ValueError("No verifiable tables for " + period + " in " + ", ".join(selected))
    return records, skipped, updated.isoformat(), period


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--table", type=schedule, choices=TABLES)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        body, _, final = nzfetch.fetch_bytes(URL, expect_json=False, allowed_hosts={HOST}, timeout=15, max_bytes=900_000)
        if final != URL:
            raise ValueError("Unexpected CCS redirect")
        page = body.decode("utf-8", "replace")
        selected = [args.table] if args.table else list(TABLES)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        rows, skipped, updated, period = parse(page, today, selected)
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=updated)
        meta.update(currency="AUD", financial_year=period, total=13, returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped_tables_or_care_types=skipped, skipped_count=len(skipped),
                    basis="The government subsidises a percentage. " + BASIS, cap_unit="AUD per hour", selected_tables=selected)
        if date.fromisoformat(updated).year < int(period[:4]):
            meta["basis"] += " Page modification predates the financial year’s start year. Rates may be stale."
        if any(r["table"] == "younger" for r in rows):
            meta["younger_conditions"] = YOUNGER
        return result_envelope(rows, meta)
    except (ValueError, ET.ParseError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify CCS tables: "}
        return error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, URL)
        print("{financial_year} | modified {latest_data} | retrieved {retrieved_at} | {returned} of {total} rows".format(**m))
        print("AUD. Hourly caps in AUD per hour.", m["basis"])
        if m["partial"]:
            print("PARTIAL. Could not verify", ", ".join(m["skipped_tables_or_care_types"]))
        if "younger_conditions" in m:
            print(m["younger_conditions"])
        for row in data["results"]:
            if row["table"] == "caps":
                print("{care_type} | below school age {below_school_age} | school age {school_age}".format(**row))
            else:
                print("{table} | {family_income} | {subsidy_rate}".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
