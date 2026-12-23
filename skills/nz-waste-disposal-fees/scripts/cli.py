#!/usr/bin/env python3
"""Read one NZ council's published waste disposal fee schedule."""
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
                  "https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Rubbish-Disposal-Fees"),
    "horowhenua": ("Horowhenua District Council",
                   "https://www.horowhenua.govt.nz/Services/Home-Property/Rubbish-Recycling/Rubbish-Recycling-Fees-Charges"),
    "tasman": ("Tasman District Council", "https://www.tasman.govt.nz/my-council/fees-and-charges"),
}
TITLES = {"whangarei": "Rubbish disposal fees and charges", "horowhenua": "Rubbish & Recycling - Fees & Charges",
          "tasman": "Fees and charges"}
SECTIONS = {
    "whangarei": ["Rubbish service at kerbside", "Rubbish services at all Council transfer stations"],
    "horowhenua": ["Council Rubbish Bags", "Levin Waste Transfer Station",
                   "Foxton and Shannon Waste Transfer Stations", "E-Waste (Electronic Waste)",
                   "Special, Prohibited Wastes and Other Fees", "Solid Waste Collectors & Recycling Crates"],
    "tasman": ["Waste Management charges"],
}
# Counts before any excluded regional landfill section, excluding the table header.
COUNTS = {"whangarei": [5, 25], "horowhenua": [1, 17, 16, 30, 10, 10], "tasman": [73]}
SUBHEADS = {"Large Station Wagons and SUVs", "Car Boot Fees",
            "Vans / Utes / Trailers / Trucks / Vehicles Fees", "Recycling Crates"}
WARNING = ("GST inclusive unless stated. Prices can change. Last revision time, current acceptance, "
           "site availability and individual charges unknown. Keep notes, minimums and units with rates.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(condition):
    if not condition:
        raise ValueError("Changed waste fee table")


def text(value):
    value = value.replace("<sup>3</sup>", "³")
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def fee(value):
    if value in ("Not accepted", "Free", "Free (up to 5)", "No charge", "No Charge", "At mixed refuse charge", "POA"):
        return value
    dollars = r"\$(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{2})?"
    require(re.fullmatch(r"(?:As above \+ )?" + dollars + r"(?: per (?:m³|tonne|litre)| each| ea|/ ?(?:tonne|vehicle|m³)(?: of light waste)?)?", value)
            or re.fullmatch(dollars + r" per tonne \(Foxton\) " + dollars + r" per m³ \(Shannon\)", value))
    return value


def cells(row):
    parts = re.findall(r"<t[dh]\b([^>]*)>(.*?)</t[dh]>", row, re.S)
    require(parts and len(parts) == len(re.findall(r"<t[dh]\b", row)) and "rowspan" not in row)
    spans = [i for i, (attrs, _) in enumerate(parts) if "colspan" in attrs]
    require(all('colspan="2"' in parts[i][0] for i in spans))
    return [text(content) for _, content in parts], spans


def read_table(table, council, index, year):
    raw = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    require(raw and len(raw) == table.count("<tr") == table.count("</tr>"))
    (head, spans), *rows = map(cells, raw)
    require(not spans)
    levin = council == "horowhenua" and index == 1
    if council == "tasman":
        require(head == ["Waste Management", f"Charges from 1 July {year} incl. GST"])
        boundary, = [i for i, (cols, _) in enumerate(rows) if cols[0].startswith("York Valley and Eves Valley landfill charges")]
        rows = rows[:boundary]
    elif council == "whangarei":
        require(head == ["", "Amount"])
    elif levin:
        require(len(head) == 3 and head[0].endswith(f"Fees from 1 July {year}")
                and head[1:] == ["Green Waste", "General Waste"])
    else:
        label = "Solid Waste Disposal Fees (Foxton & Shannon Waste Transfer Stations)" if index == 2 else ""
        require(head == [label, f"{year}/{str(year+1)[-2:]} Fees (from 1 July {year})"])
    require(len(rows) == COUNTS[council][index])
    lines = []
    for cols, spans in rows:
        item, *amounts = cols
        require(item)
        if not amounts:
            require(spans == [0] and (council == "tasman" or (levin and item == "Mixed loads at General Waste Rate")))
            lines.append(dict(note=item))
        elif levin and len(amounts) == 2:
            require(not spans)
            lines.append(dict(item=item, green_waste=fee(amounts[0]), general_waste=fee(amounts[1])))
        elif amounts == [""] and council == "horowhenua" and item in SUBHEADS:
            require(not spans)
            lines.append(dict(note=item))
        else:
            require(len(amounts) == 1 and spans == ([1] if levin else []))
            if council == "horowhenua" and item == "Vans / Utes / Trailers / Trucks - General":
                require("(Foxton)" in amounts[0] and "(Shannon)" in amounts[0])
            lines.append(dict(item=item, fee=fee(amounts[0])))
    if levin:
        require(lines[0].get("note") and sum("green_waste" in r for r in lines) == 6)
    return lines


def parse(page, council, today):
    body = page[page.rfind("<h1"):]
    require(text(body.split("</h1>", 1)[0]) == TITLES[council] and body.count("</html>") == 1
            and "\ufffd" not in body and not re.search(r"""rel\s*=\s*["']?next\b""", page, re.I))
    tables = list(re.finditer(r"<table\b[^>]*>(.*?)</table>", body, re.S))
    require(tables and len(tables) == body.count("<table") == body.count("</table>"))
    year = today.year if today.month >= 7 else today.year - 1
    end = year + 1
    intro = text(body[:tables[0].start()])
    pos = 0
    if council == "whangarei":
        require(f"{year}-{str(end)[-2:]} financial year" in intro and "GST inclusive (unless otherwise stated)" in intro)
    elif council == "horowhenua":
        require(f"GST inclusive and apply from 1 July {year} to 30 June {end}" in intro)
    else:
        i, = [i for i, m in enumerate(tables) if text(m[1]).startswith("Waste Management Charges from")]
        pos = tables[i-1].end() if i else 0
        tables = [tables[i]]
    results = []
    require(len(tables) == len(SECTIONS[council]))
    for i, (name, m) in enumerate(zip(SECTIONS[council], tables)):
        context = text(body[pos:m.start()])
        require(name in context)
        pos = m.end()
        offset = context.find(name) if i else context.rfind(name)
        context = context[offset + len(name):].strip()
        if council == "whangarei" and i == 1:
            require("do not set the charges for the Re:Sort Centre" in context)
        if council == "horowhenua" and i in (1, 2):
            require("EFTPOS only, no cash" in context and (i != 1 or "privately owned" in context))
        if i == 1:
            previous = text(body[tables[0].end():m.start()]).split(name)[0].strip()
            require(("post code" if council == "whangarei" else "variation in prices") in previous)
            results[0]["conditions"] = previous
        if council == "tasman":
            require("may be amended" in context)
            context += " Regional landfill rates excluded."
        results.append(dict(section=name, conditions=context, rows=read_table(m[1], council, i, year)))
    return f"{year}/{end}", results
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
        latest, fees = parse(page, args.council, datetime.now(NZ).date())
        meta = provenance(url, owner, latest_data=latest, licence=f"© {owner}. Personal non-commercial use.")
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees), paging_complete=True,
                    fee_rows=sum("item" in line for group in fees for line in group["rows"]),
                    warning=WARNING)
        return result_envelope(fees, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except (ValueError, IndexError):
        return error_envelope(6, "Missing, changed or out-of-period waste disposal fees. Charges unknown.", provenance(url, owner))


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
        print(WARNING)
        for group in data["results"]:
            print("\n" + group["section"])
            if group["conditions"]:
                print(group["conditions"])
            for line in group["rows"]:
                if "note" in line:
                    print(line["note"])
                elif "fee" in line:
                    print(line["item"], "|", line["fee"])
                else:
                    print(line["item"], "| Green waste", line["green_waste"], "| General waste", line["general_waste"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
