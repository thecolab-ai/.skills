#!/usr/bin/env python3
"""Read one NZ council's building consent fee tables in source order."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCES = {
    "whangarei": ("Whangārei District Council",
                  "https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Building-Control-Fees"),
    "horowhenua": ("Horowhenua District Council",
                   "https://www.horowhenua.govt.nz/Services/Building-Planning-Services/Building/Building-Consents-Information/Building-Consents/Building-Fees-Charges"),
}
TITLES = {"whangarei": "Building control fees and charges", "horowhenua": "Building - Fees & Charges"}
SECTIONS = ["Project Information Memorandum (PIM) application", "Residential building consents",
            "Residential Certificate of Acceptance", "Commercial building consents",
            "Commercial Certificate of Acceptance", "Other applications, functions or services",
            "Building Warrant of Fitness and compliance schedules", "Subscriptions and publications"]
COUNTS = {"whangarei": [11, 13, 13, 12, 12, 31, 6, 3], "horowhenua": [21, 39, 19, 2]}
WARNING = ("GST inclusive unless stated. Keep all conditions, fees and levies together. "
           "Revision date, current charges and individual totals unknown.")
DOLLARS = r"\$(?:\d+|\d{1,3}(?:,\d{3})+)\.\d{2}"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(condition):
    if not condition:
        raise ValueError("Invalid building fee table")


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def cells(table, expected):
    raw = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    require(expected == len(raw) == table.count("<tr") == table.count("</tr>"))
    rows = []
    for row in raw:
        values = [text(s) for _, s in re.findall(r"<(td|th)\b[^>]*>(.*?)</\1>", row, re.S)]
        require(values and len(values) == len(re.findall(r"<t[dh]\b", row)))
        require(text(row) == " ".join(filter(None, values)))
        rows.append(values)
    require(text(table) == " ".join(text(r) for r in raw))
    return rows


def whangarei(index, rows):
    require(rows[0] == ["", "Amount"])
    items = []
    if 1 <= index <= 4:
        consent = index in (1, 3)
        require(rows[1] == (["(includes PA)*", "(includes PIM)*"] if consent else ["(includes PA)*"]))
        require(rows[2][0] == "Estimated value of the building project")
        if consent:
            require(rows[2][1:] == ["Estimated number of inspections required",
                                    "Includes inspection instalment based on estimated inspections required"])
        else:
            require(rows[2][1:] == ["Includes 1 inspection. Additional inspection fees may apply"])
        for row in rows[3:]:
            require(len(row) == (4 if consent else 2) and row[0])
            require(all(re.fullmatch(DOLLARS, v) for v in row[-len(rows[1]):]))
            if consent:
                require(re.fullmatch(r"[1-9][0-9]?", row[1]))
                items.append(dict(item=row[0], estimated_inspections=row[1], includes_pa=row[2], includes_pim=row[3]))
            else:
                items.append(dict(item=row[0], includes_pa=row[1]))
        return dict(section=SECTIONS[index], headings=rows[1:3], rows=items)
    for n, row in enumerate(rows[1:]):
        if index == 0 and n % 2 == 0:
            require(len(row) == 1 and "PIM" in row[0])
            items.append(dict(heading=row[0]))
        else:
            require(len(row) == 2 and row[0] and re.fullmatch(DOLLARS, row[1]))
            items.append(dict(item=row[0], fee=row[1]))
    return dict(section=SECTIONS[index], rows=items)


def horowhenua(index, rows, year):
    label, amount = rows[0]
    require(label.startswith(("Section A:", "Section B:", "Section C:", "Administrative Services")[index]))
    content = rows[1:]
    if index == 0:
        require(not amount and content[0][0] == "Work Type: Building Consent Fee")
        _, amount = content.pop(0)
    require(amount in [f"{year}/{end} Fees (from 1 July {year})" for end in (year + 1, str(year + 1)[2:])])
    items = []
    if index < 2:
        note, = content.pop()
        require(note.startswith(("Fixed Initial Fee Notes:", "Non-Fixed Building Consent Fee Notes:")[index])
                and "reconciliation" in note)
    for row in content:
        name, fee = row
        require(name)
        if index == 2 and name == "Other Fees and Charges" and not fee:
            items.append(dict(heading=name))
            continue
        require(re.fullmatch(DOLLARS, fee) or
                re.fullmatch(DOLLARS + r" (?:per (?:title|page|hour)|\+ \$[\d.]+ per specified system\..+)", fee)
                or re.fullmatch(r"[\d.]+% of the value of work - capped at a value of work of \$[0-9,]+\.\d{2}", fee)
                or re.fullmatch(DOLLARS + r" \(including GST\) per \$1,000 .+ or more", fee)
                or fee in ("Time-based hourly rate (or part thereof)", "Cost plus 20%", "Set by legislation",
                           "Charged as time-based fees and other charges – see Section B."))
        items.append(dict(item=name, fee=fee))
    group = dict(section=label, rows=items)
    if index < 2:
        group["notes"] = note
    return group


def parse(page, council, today):
    body = page[page.rfind("<h1"):]
    require(text(body.split("</h1>", 1)[0]) == TITLES[council] and body.count("</html>") == 1
            and "\ufffd" not in body and not re.search(r"""rel\s*=\s*["']?next\b|[?&]page=|load more""", page, re.I))
    tables = list(re.finditer(r"<table\b[^>]*>(.*?)</table>", body, re.S))
    require(len(COUNTS[council]) == len(tables) == body.count("<table") == body.count("</table>"))
    year = today.year if today.month >= 7 else today.year - 1
    end = year + 1
    intro = text(body[:tables[0].start()])
    results = []
    if council == "whangarei":
        require(f"{year}-{str(end)[-2:]} financial year" in intro and "GST inclusive (unless otherwise stated)" in intro)
        general = ""
    else:
        require(f"GST inclusive and apply from 1 July {year} to 30 June {end}" in intro)
        general = intro[intro.index("General Notes"):]
        require("BRANZ" in general and "processing system fee" in general)
    pos = 0
    for i, table in enumerate(tables):
        before = text(body[pos:table.start()])
        pos = table.end()
        rows = cells(table[1], COUNTS[council][i])
        if council == "whangarei":
            title = SECTIONS[i]
            offset = before.rindex(title)
            if i == 1:
                general = before[:before.index("Building consent applications")]
                require(all(s in general for s in ("BRANZ", "MBIE", "Accreditation levy", "portal charges",
                                                    "per inspection type")))
                before = before[len(general):offset]
            elif 2 <= i <= 5:
                stop = before.index("Commercial The fees") if i == 3 else offset
                require("BRANZ" in before[:stop] and "Certificate of Acceptance" in before[:stop])
                results[-1]["notes"] = before[:stop].strip()
                before = before[stop:offset] + before[offset + len(title):]
            else:
                before = before[offset + len(title):]
            if i in (0, 1, 3, 5, 6):
                require("instalments only" in before)
            group = whangarei(i, rows)
            group["conditions"] = before.strip()
        else:
            require(i == 0 or not before)
            group = horowhenua(i, rows, year)
        results.append(group)
    return f"{year}/{end}", general, results

def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES,
                        type=lambda s: s.strip().casefold().replace("ā", "a").replace(" ", "-"))
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["whangarei"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        page = nzfetch.fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=2_000_000)
        latest, general, fees = parse(page, args.council, datetime.now(NZ).date())
        meta = provenance(url, owner, latest_data=latest, licence=f"© {owner}. Personal non-commercial use.")
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees), paging_complete=True,
                    fee_rows=sum("item" in line for group in fees for line in group["rows"]),
                    general_notes=general, warning=WARNING)
        if any("$2,5000,000.00" in line.get("fee", "") for g in fees for line in g["rows"]):
            meta["warning"] += " Unusual digit grouping in processing system cap. Intended cap unknown."
        return result_envelope(fees, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except (ValueError, IndexError):
        return error_envelope(6, "Missing, changed or out-of-period building fees. Charges unknown.", provenance(url, owner))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(meta["licence"], meta["latest_data"], "Pacific/Auckland · NZD")
        print(f"{meta['total']} sections · {meta['fee_rows']} fee rows · all included sections shown")
        print(meta["warning"], meta["general_notes"])
        for group in data["results"]:
            print("\n" + group["section"])
            if group.get("conditions"):
                print(group["conditions"])
            for heading in group.get("headings", []):
                print(" | ".join(heading))
            for line in group["rows"]:
                print(" | ".join(f"{key}: {value}" for key, value in line.items()))
            if group.get("notes"):
                print(group["notes"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
