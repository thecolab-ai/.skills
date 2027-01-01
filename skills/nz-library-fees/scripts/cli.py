#!/usr/bin/env python3
"""Read NZ council library charges."""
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
    "waitaki": ("Waitaki District Council", "https://www.waitaki.govt.nz/Services/Fees-and-Charges/Library-fees"),
}
MONEY = r"\$[0-9]+\.[0-9]{2}"
PRICE_RANGE = MONEY + r" *[-\u2010-\u2015\u2212] *" + MONEY
TABLE = r"<table\b.*?</table>"
ROW = r"<tr\b.*?</tr>"

ROWSPAN = re.compile(r"<t[dh]\b[^>]*\srowspan\b", re.I)
COLSPAN = re.compile(r"<t[dh]\b[^>]*\scolspan\b", re.I)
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
        raise ValueError("Incomplete, changed or out-of-period library fee schedule")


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


def table_rows(table):
    rows = re.findall(ROW, table, re.S)
    require(rows and len(rows) == table.count("<tr") == table.count("</tr>"))
    require(not hidden(re.sub(ROW, "", table, flags=re.S)))
    return rows


def header(row):
    require(not hidden(row) and "<td" not in row and not ROWSPAN.search(row))
    return [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", row, re.S)]


def cells(row):
    return re.findall(r"<td\b[^>]*>.*?</td>", row, re.S)


def waitaki(page, year, period):
    (intro, table), = re.findall(r"(<h1\b[^>]*>Library fees</h1>.*?)(" + TABLE + r")\s*</div>", page, re.S)
    notes = [clean(n) for n in re.findall(r"<li>.*?</li>", intro, re.S)]
    require(not hidden(intro) and len(notes) == 3 and notes[0] == "All fees and charges are inclusive of GST."
            and notes[1].endswith(f"period 1 July {year} to 30 June {year+1}.")
            and "non fiction" in plain(notes[2]) and "unless" in notes[2] and "New Release" in notes[2])
    rows = table_rows(table)
    require(header(rows[0]) == ["Activity", "Basis for charge", f"{period} charges (incl GST)"])
    entries = []
    remaining, shared = 0, ""
    for row in rows[1:]:
        parts = cells(row)
        intact = (len(parts) == row.count("<td") == row.count("</td>")
                  and not COLSPAN.search(row) and not hidden(row) and "<th" not in row)
        # A shared activity can still identify later rows if its own price is missing.
        span = parts and re.match(r"""<td\b[^>]*\srowspan\s*=\s*(["']?)([0-9]{1,2})\1(?=[\s>])""", parts[0], re.I)
        if len(parts) == 3 or (span and remaining <= 0):
            if ROWSPAN.search(parts[0]) and not span:
                intact = False
            label = clean(parts[0])
            remaining = int(span[2]) - 1 if span else 0
            shared = label if not hidden(row.split("<td", 1)[0] + parts[0]) else ""
            parts = parts[1:]
        else:
            label = shared if remaining > 0 else ""
            remaining -= 1
        basis, amount = map(clean, parts) if len(parts) == 2 else ("", "")
        if any(ROWSPAN.search(part) for part in parts):
            intact = False
        activity = plain(label)
        if activity == "interloans" and "charges from the lending library" not in plain(basis):
            intact = False
        if activity == "3d printing" and not re.fullmatch(MONEY + " per gram and " + MONEY + " printing charge", amount):
            intact = False
        entries.append((label, basis, amount if intact and plain(basis) else ""))
    return [("Library fees", 29, None, entries)], " ".join(notes)


def otorohanga(page, year, period):
    (intro, table), = re.findall(r'(<div class="accordion-body ss-content">\s*<p>Library Fees.*?)(' +
                                 TABLE + r")\s*</div>", page, re.S)
    gst = "All fees and charges are inclusive of GST (except as noted *)."
    require(not hidden(intro) and clean(intro) ==
            f"Library Fees and Charges approved for 1 July {year} to 30 June {year+1}. " + gst)
    rows = table_rows(table)
    require(header(rows[0]) == ["Library Fees", "Fee (incl GST)"])
    sizes = {"Gold Card": 4, "Standard Card": 5, "Other Fees & Charges": 13,
             "Programmes Room": 1, "Makerspace": 11}
    groups, notes = [], {}
    for row in rows[1:]:
        if "<th" in row:
            title, = header(row)
            require(title in sizes)
            groups.append((title, sizes[title], []))
        elif 'class="feenote"' in row:
            key = groups[-1][0] if groups else "all"
            require(key not in notes and not hidden(row) and not ROWSPAN.search(row))
            notes[key] = clean(row)
        else:
            require(groups)
            parts = cells(row)
            label = clean(parts[0]) if parts else ""
            intact = (len(parts) == row.count("<td") == row.count("</td>") == 2
                      and not hidden(row) and not ROWSPAN.search(row) and not COLSPAN.search(row))
            groups[-1][2].append((label, None, clean(parts[1]) if intact else ""))
    require([title for title, _, _ in groups] == list(sizes) and set(notes) == {"all", "Standard Card"})
    require("dont charge overdue fees" in plain(notes["all"]) and "replacement cost" in notes["all"]
            and "not returned within 3 months" in notes["all"] and "Free fiction" in notes["Standard Card"])
    return [(title, size, notes.get(title), rows) for title, size, rows in groups], gst + " " + notes["all"]


def parse(page, council, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require(page.count("</html>") == 1 and "<!--" not in page and
            not has_next(page))
    year = today.year - (today.month < 7)
    period = f"{year}/{str(year+1)[-2:]}"
    read = otorohanga if council == "otorohanga" else waitaki
    groups, conditions = read(page, year, period)
    fees, skipped = [], []
    for section, expected, note, rows in groups:
        counts = Counter((plain(k), plain(basis)) for k, basis, _ in rows)
        for i, (label, basis, amount) in enumerate(rows, 1):
            valid = re.fullmatch(PRICE_RANGE + "|" + MONEY + "(?: per gram and " + MONEY + " printing charge)?"
                                 "|Free|No Fee|Variable|Replacement cost", amount)
            activity = plain(label)
            if activity.startswith(("cancelled library material charge", "sale of books")):
                valid = re.fullmatch(PRICE_RANGE, amount)
            if not activity or not valid or counts[activity, plain(basis)] != 1:
                skipped.append(f"{section} / row {i} / {label or 'unknown activity'} / {basis or ''}".rstrip(" /"))
                continue
            fees.append(dict(section=section, activity=label, basis=basis, fee_nzd=amount, conditions=note))
        skipped.extend([section + " / missing charge"] * (expected - len(rows)))
    require(fees)
    return fees, skipped, period, conditions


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
        fees, skipped, period, note = parse(page, args.council, datetime.now(NZ).date())
        rights = f"© {owner}. See reuse terms."
        meta = provenance(url, owner, latest_data=period, licence=rights)
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees) + len(skipped), returned=len(fees),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    paging_complete=True, conditions=note,
                    scope="Library fees only. No invoice totals.")
        return result_envelope(fees, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify library fees: {exc}", provenance(url, owner))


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
                if row["conditions"]:
                    print(row["conditions"])
            print(" | ".join(filter(None, (row["activity"], row["basis"], row["fee_nzd"]))))
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
