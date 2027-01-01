#!/usr/bin/env python3
"""Read NZ council water, wastewater and stormwater connection charges."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCES = {
    "otorohanga": ("Ōtorohanga District Council", "https://www.otodc.govt.nz/about-council/fees-and-charges"),
    "mackenzie": ("Mackenzie District Council", "https://www.mackenzie.govt.nz/council/fees-and-charges"),
}
WATER = "Asset Management - Water Supply by the Meter (Minimum Annual Fees)"
MONEY = r"\$(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\.[0-9]{2}"
TABLE = r"<table\b.*?</table>"
ROW = r"<tr\b.*?</tr>"

ROWSPAN = re.compile(r"<t[dh]\b[^>]*\srowspan\b", re.I)
CELL_SPAN = re.compile(r"<t[dh]\b[^>]*\s(?:row|col)span\b", re.I)
REL = re.compile(r"""\srel\s*=\s*("[^"]*"|'[^']*'|[^\s>"']+)""", re.I)


def has_next(page):
    # Decode entities inside attribute values only. A rel can list several link types.
    return any("next" in html.unescape(value.strip("\"'")).casefold().split() for value in REL.findall(page))


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok):
    if not ok:
        raise ValueError("Incomplete, changed or out-of-period connection fee schedule")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def hidden(raw):
    return re.search(r"<(?:del|strike|s|template|script|style)\b|\shidden\b|\saria-hidden\s*=\s*['\"]?true\b|"
                     r"class=[^>]*\bhidden\b|display\s*:\s*none|visibility\s*:\s*hidden|line-through|\ufffd",
                     html.unescape(raw), re.I)


def table_rows(table, expected):
    rows = re.findall(ROW, table, re.S)
    require(rows and len(rows) == table.count("<tr") == table.count("</tr>"))
    require(not hidden(re.sub(ROW, "", table, flags=re.S)) and not hidden(rows[0]))
    headings = [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)]
    require(not ROWSPAN.search(rows[0]) and list(map(plain, headings)) == list(map(plain, expected)))
    return rows[1:]


def cells(row):
    values = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
    label = values[0] if values else ""
    intact = (len(values) == row.count("<td") == row.count("</td>") == 2 and
              "<th" not in row and not CELL_SPAN.search(row) and not hidden(row))
    return label, values[1] if intact else ""


def otorohanga(page, year, period):
    groups = []
    for section, expected in (("Sewer Connection", ["Sewer Connection"]),
                              ("Stormwater", ["Stormwater Network Connection"]),
                              ("Water Connection Charges", ["Ōtorohanga Community", "Kāwhia Community",
                                                            "Rural Water Supplies", "Other Water Charges - All Water Schemes"])):
        block, = re.findall(r'(<div class="accordion-body ss-content">\s*<p>' + section +
                            r' Fees and Charges approved for .*?)</div>', page, re.S)
        intro = block.split("<table", 1)[0]
        require(not hidden(intro) and clean(intro) == (
            f"{section} Fees and Charges approved for 1 July {year} to 30 June {year+1}. "
            "All fees and charges are inclusive of GST (except as noted *)."))
        tables = re.findall(TABLE, block, re.S)
        require(len(tables) == block.count("<table") == block.count("</table>") == len(expected))
        for title, table in zip(expected, tables):
            full = title
            if title.endswith(("Community", "Supplies")):
                full += " - (For Water Consumption Charges please go to Properties & Rates and select Water Rates)"
            rows = table_rows(table, [full, "Fee (incl GST)"])
            notes, areas = [], []
            if title.startswith("Other Water"):
                boundary, = [i for i, row in enumerate(rows) if clean(row).startswith("Taking Water from a Fire Hydrant")]
                rows = rows[:boundary]
            for row in rows:
                if 'class="feenote"' in row:
                    require(not areas and not hidden(row) and not ROWSPAN.search(row))
                    notes.append(clean(row))
                elif 'class="feesubheading"' in row:
                    require(not hidden(row) and 'colspan="2"' in row and not ROWSPAN.search(row))
                    areas.append((clean(row), []))
                else:
                    if not areas:
                        areas.append((None, []))
                    areas[-1][1].append(cells(row))
            note = " ".join(notes)
            if section == "Sewer Connection":
                require("other approved contractors" in note and "application fee and capital contribution" in note)
            if title == "Rural Water Supplies":
                require("subject to Rural Water Scheme Committee approval" in note and len(areas) == 1
                        and "stock only" in plain(areas[0][0]))
                counts = [3]
            elif title.endswith("Community") or section == "Sewer Connection":
                community = "Ōtorohanga Community" if section == "Sewer Connection" else title
                require([plain(a) for a, _ in areas] == [plain("Within " + community), plain("Outside " + community)])
                counts = [2, 3]
            else:
                require([a for a, _ in areas] == [None])
                counts = [3]
            for (area, entries), count in zip(areas, counts):
                groups.append((section, title, area, note, count, entries))
    return groups, None, "GST inclusive except where marked *."


def mackenzie(page, year, period):
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    require(modified.tzinfo)
    gst = "Unless stated otherwise all fees and charges are inclusive of GST."
    notice, = [r for r in re.findall(r"<ul\b.*?</ul>", page, re.S) if gst in clean(r)]
    require(not hidden(notice))
    groups = []
    tables = re.findall(r"<h4>([^<]*)</h4>\s*(" + TABLE + ")", page, re.S)
    for heading, count in (("Wastewater Supply", 2), (WATER, 10)):
        table, = [table for title, table in tables if plain(title) == plain(heading)]
        rows = table_rows(table, ["", "Fees " + period])
        # Exclude pond disposal, consumption and part-year rates.
        entries = [cells(r) for r in rows if not re.match(
            r"Septic tank/|Charges in lieu of|(?:Fairlie|Tekapo|Twizel|Burkes Pass) *[-\u2010-\u2015\u2212]", clean(r))]
        service = "Water Supply" if heading == WATER else heading
        groups.append((service, heading, None, "", count, entries))
    try:
        updated = modified.astimezone(NZ).date()
    except OverflowError as exc:
        raise ValueError("Invalid page update date") from exc
    return groups, updated, gst


def valid(service, label, amount):
    key = plain(label)
    if service == "Water Connection Charges" and key.startswith(("application", "administration")):
        return key.endswith("fee non refundable") and re.fullmatch(MONEY, amount)
    if label.startswith("Water connection (20mm)"):
        return "plus reinstatement" in label and re.fullmatch(MONEY + r" \+ reinstatement", amount)
    if label == "Water connection (commercial)":
        return re.fullmatch(r"Actual Cost \+[0-9]+%", amount)
    if key.startswith(("back flow", "change restrictor")):
        return re.fullmatch(r"Actual \+[0-9]+%", amount) and ("%" not in label or label.endswith(amount))
    if label.startswith("Standard Domestic Connection"):
        return (re.search(r"[0-9]+mm service within [0-9]+(?:\.[0-9]+)?m of the water main", label)
                and amount == "Quote")
    if label.startswith(("Connection", "Capital Contribution", "Disconnection")):
        return plain(amount) in {"actual costs", "poa", "price on application", "set on application",
                                 "fixed price quote to be provided by council approved contractor"}
    return key.startswith(("application", "administration fee", "inspections/", "meter special read",
                           "water meter testing", "special meter reading", "on site pipe",
                           "re allocation of units rural supply", "water disconnection")) and re.fullmatch(MONEY, amount)


def parse(page, council, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require(page.count("</html>") == 1 and "<!--" not in page and
            not has_next(page))
    year = today.year - (today.month < 7)
    period = f"{year}/{str(year+1)[-2:]}"
    read = otorohanga if council == "otorohanga" else mackenzie
    groups, modified, gst = read(page, year, period)
    require(not modified or modified <= today)
    fees, skipped = [], []
    for service, section, area, note, expected, rows in groups:
        prefix = " / ".join(filter(None, (section, area)))
        counts = Counter(plain(k) for k, _ in rows)
        for i, (label, amount) in enumerate(rows, 1):
            if counts[plain(label)] != 1 or not valid(service, label, amount):
                skipped.append(f"{prefix} / row {i} / {label or 'unknown charge'}")
                continue
            fees.append(dict(service=service, section=section, area=area, conditions=note or None,
                             charge=label, fee_nzd=amount))
        for _ in range(expected - len(rows)):
            skipped.append(prefix + " / missing charge")
    require(fees)
    return fees, skipped, period, modified.isoformat() if modified else None, gst


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES, type=plain)
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["otorohanga"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={urlsplit(url).hostname},
                                             timeout=15, max_bytes=1500000)
        if final not in (url, url + "/"):
            raise ValueError("Unexpected redirect away from the requested page.")
        page = body.decode("utf-8")
        fees, skipped, period, updated, note = parse(page, args.council, datetime.now(NZ).date())
        rights = f"© {owner}. See reuse terms."
        meta = provenance(url, owner, latest_data=period, licence=rights)
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees) + len(skipped), returned=len(fees),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    page_updated=updated, paging_complete=True, conditions=note,
                    scope="Connection and service charges only. Quotes and additional costs may apply.")
        return result_envelope(fees, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify water connection fees: {exc}", provenance(url, owner))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["licence"], m.get("latest_data", "date unknown"), "(NZ)")
        print(m["returned"], "of", m["total"], "fees in NZD.", m["scope"], m["conditions"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        if m["page_updated"]:
            print("Page updated", m["page_updated"])
        section = None
        for row in data["results"]:
            if (row["section"], row["area"]) != section:
                print(" / ".join(dict.fromkeys(filter(None, (row["service"], row["section"], row["area"])))))
                if row["conditions"]:
                    print(row["conditions"])
            section = row["section"], row["area"]
            print(row["charge"], row["fee_nzd"], sep=" | ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
