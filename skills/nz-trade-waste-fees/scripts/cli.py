#!/usr/bin/env python3
"""Read NZ council trade waste charges."""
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
    "palmerston-north": ("Palmerston North City Council", "https://www.pncc.govt.nz/Council/Fees-and-charges/Trade-waste-fees-and-charges"),
    "tauranga": ("Tauranga City Council", "https://www.tauranga.govt.nz/council/fees-and-charges/trade-waste-fees"),
}
UNSPECIFIED = {"flow", "suspended solids", "chemical oxygen demand"}
MONEY = r"\$(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{2})?"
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
        raise ValueError("Incomplete, changed or out-of-period trade waste fee schedule")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw.replace("m<sup>3</sup>", "m³"))).split())


def hidden(raw):
    return re.search(r"<(?:del|strike|s|template|script|style)\b|\shidden\b|\saria-hidden\s*=\s*['\"]?true\b|"
                     r"class=[^>]*\bhidden\b|display\s*:\s*none|visibility\s*:\s*hidden|line-through|\ufffd",
                     html.unescape(raw), re.I)


def table_rows(table):
    rows = re.findall(ROW, table, re.S)
    require(rows and len(rows) == table.count("<tr") == table.count("</tr>"))
    require(not hidden(re.sub(ROW, "", table, flags=re.S)))
    return rows


def header(row):
    require(not hidden(row) and "<td" not in row and not ROWSPAN.search(row))
    return [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", row, re.S)]


def cells(row, width=2):
    values = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
    if (len(values) != width or row.count("<td") != width or row.count("</td>") != width or
            not all(map(plain, values)) or hidden(row) or CELL_SPAN.search(row) or "<th" in row):
        return (values[0] if values else "", "", "")
    return (*values, "") if width == 2 else tuple(values)


def palmerston(page, year, period):
    block, = re.findall(r'(<p>All fees and charges include GST.*?)(?=<div class="related-information-section")',
                        page, re.S)
    intro, admin, discharge, *rest = block.split("<h2>")
    require(len(rest) <= 1)
    tanker = rest[0] if rest else ""
    require(not hidden(intro) and clean(intro) ==
            f"All fees and charges include GST. Effective 1 July {year} to 30 June {year+1}.")
    groups = []
    for part, title, size in ((admin, "Administrative charges (fixed)", 8), (discharge, "Trade waste charges", 4)):
        require(part.startswith(title + "</h2>") and part.count("<table") == part.count("</table>") == 1)
        rows = table_rows(part)
        require(header(rows[0]) == ["Fee type", "Cost", "Description"])
        groups.append((title, size, [cells(row, 3) for row in rows[1:]]))
    title = "Tankered waste charge"
    require(not tanker or tanker.startswith(title + "</h2>"))
    desc, _, price = clean(tanker.partition("</h2>")[2]).rpartition(": ")
    groups.append((title, 1, [(title, price if desc and not hidden(tanker) else "", desc)]))
    return groups, "All fees and charges include GST."


def grouped(table, headings, note=None):
    require(table.count("<table") == table.count("</table>") == 1)
    groups = []
    for row in table_rows(table):
        if "<th" in row:
            require(len(groups) < len(headings))
            columns, size = headings[len(groups)]
            require(header(row) == columns)
            groups.append((columns[0], size, []))
        elif note and clean(row) == note:
            require(not hidden(row) and not ROWSPAN.search(row) and len(groups) == 1)
            note = None
        else:
            require(groups)
            groups[-1][2].append(cells(row))
    require(len(groups) == len(headings) and not note)
    return groups


def tauranga(page, year, period):
    (intro, table), = re.findall(r"(<h2>A full list of(?:&nbsp;| )Trade waste fees</h2>.*?)(" + TABLE +
                                 r")\s*</div>", page, re.S)
    gst = "All fees in the following tables are stated inclusive of GST, unless otherwise stated."
    require(not hidden(intro) and clean(intro) == f"A full list of Trade waste fees As at 1 July {year} " + gst)
    note = "Note: Any additional hours to process applications will be charged out at staff hourly rate."
    groups = grouped(table, [(["Trade Waste", period], 11), (["Staff hourly rates", period], 2),
                             (["Trade waste testing", period], 1)], note)
    return groups, gst + " " + note


def otorohanga(page, year, period):
    (intro, table), = re.findall(r'(<div class="accordion-body ss-content">\s*<p>Trade Waste Fees.*?)(' +
                                 TABLE + r")\s*</div>", page, re.S)
    gst = "All fees and charges are inclusive of GST (except as noted *)."
    require(not hidden(intro) and clean(intro) ==
            f"Trade Waste Fees and Charges approved for 1 July {year} to 30 June {year+1}. " + gst)
    groups = grouped(table, [(["Trade Waste", "Fee (incl GST)"], 0), (["Trade Waste Bylaw"], 5),
                             (["Discharge of Septic Tank Waste"], 2)])
    require(not groups[0][2])
    return groups[1:], gst


def valid(section, label, amount):
    if not label or not amount:
        return False
    if section == "Administrative charges (fixed)":
        for prefix, suffix in (("Compliance monitoring: conditional", " per sampling and analysis"),
                               ("Compliance monitoring: grease", " per inspection"), ("Trade waste application", ""),
                               ("Consent processing", " per hour"), ("Reinspection", " per inspection"),
                               ("Trade waste charge:", " per year"), ("All other premises", " per year"),
                               ("Discharge administration", " per year")):
            if label.startswith(prefix):
                return re.fullmatch(MONEY + suffix, amount)
        return False
    if section == "Trade waste charges":
        return any(label.startswith(key) and re.fullmatch(MONEY + unit, amount)
                   for key, unit in (("Volume", "/m³"), ("Suspended", "/kg SS"),
                                     ("Organic", "/kg BOD"), ("Phosphorous", "/kg DRP")))
    if section == "Tankered waste charge":
        return re.fullmatch(MONEY + " per 1,000 litres", amount)
    if section == "Discharge of Septic Tank Waste":
        return re.search(r"\((Within|Outside) District\)", label) and re.fullmatch(MONEY + " per m[3³]", amount)
    if section == "Trade Waste Bylaw":
        if label.startswith("Conditional Consents"):
            return amount == "Refer to Bylaw" and "Set on application" in label
        if label.startswith("Inspection Fee"):
            return re.fullmatch(MONEY + " per inspection", amount)
        return label.startswith(("Application Fee", "Controlled Consents (")) and re.fullmatch(MONEY, amount)
    if section == "Trade waste testing":
        return amount == "At cost"
    if section == "Trade Waste" and plain(label) not in UNSPECIFIED:
        if not (label.lower().startswith("trade waste applications") and label.endswith("term)")):
            return False
    return re.fullmatch(MONEY, amount)


def parse(page, council, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require(page.count("</html>") == 1 and "<!--" not in page and
            not has_next(page))
    year = today.year - (today.month < 7)
    period = f"{year}/{str(year+1)[-2:]}"
    read = {"otorohanga": otorohanga, "tauranga": tauranga, "palmerston-north": palmerston}[council]
    groups, gst = read(page, year, period)
    fees, skipped = [], []
    for section, expected, rows in groups:
        counts = Counter(plain(k) for k, _, _ in rows)
        for i, (label, amount, description) in enumerate(rows, 1):
            if counts[plain(label)] != 1 or not valid(section, label, amount):
                skipped.append(f"{section} / row {i} / {label or 'unknown charge'}")
                continue
            if section == "Trade Waste" and plain(label) in UNSPECIFIED:
                description = "Unit not stated by Tauranga City Council on this page."
            fees.append(dict(section=section, charge=label, fee_nzd=amount, description=description or None))
        skipped.extend([section + " / missing charge"] * (expected - len(rows)))
    require(fees)
    return fees, skipped, period, gst


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES,
                        type=lambda x: plain(x).replace(" ", "-"))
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
        fees, skipped, period, note = parse(page, args.council, datetime.now(NZ).date())
        rights = f"© {owner}. See reuse terms."
        meta = provenance(url, owner, latest_data=period, licence=rights)
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees) + len(skipped), returned=len(fees),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    paging_complete=True, conditions=note,
                    scope="Trade waste fees only. No invoice totals.")
        return result_envelope(fees, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify trade waste fees: {exc}", provenance(url, owner))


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
        section = None
        for row in data["results"]:
            if row["section"] != section:
                section = row["section"]
                print(section)
            print(" | ".join(filter(None, (row["charge"], row["fee_nzd"], row["description"]))))
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
