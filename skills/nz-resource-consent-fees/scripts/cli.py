#!/usr/bin/env python3
"""Read NZ council planning and resource consent fee schedules."""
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
                  "https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Resource-Management-Admin-Fees"),
    "horowhenua": ("Horowhenua District Council",
                   "https://www.horowhenua.govt.nz/Services/Building-Planning-Services/Planning/Planning-Fees-Charges"),
}
TITLES = {"whangarei": "Resource management administrative fees and charges", "horowhenua": "Planning - Fees & Charges"}
SECTIONS = {
    "whangarei": ["Applications under the Resource Management Act",
                  "Applications requiring public notification under the Resource Management Act",
                  "Pre-application meetings with Council staff", "Rejection of application",
                  "Hours over the above deposits", "Potential contaminants site search"],
    "horowhenua": ["Resource Consent Application Deposits", "Other Applications / Certificates",
                   "Processing & Monitoring Fees and Hourly Rates", "Miscellaneous Fees", "Hearing Costs / Deposits"],
}
WARNING = ("GST inclusive unless stated. Keep deposit, hourly rate and extra charge conditions together. "
           "Deposits do not establish final costs. Revision date and individual charges unknown.")
PRICE = r"\$(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{2})?"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(condition):
    if not condition:
        raise ValueError("Unrecognised resource consent fee schedule")


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def cells(table):
    raw = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    require(1 < len(raw) == table.count("<tr") == table.count("</tr>") and "rowspan" not in table)
    rows = []
    for row in raw:
        values = [text(s) for _, s in re.findall(r"<(td|th)\b[^>]*>(.*?)</\1>", row, re.S)]
        require(values and len(values) == len(re.findall(r"<t[dh]\b", row)) == len(re.findall(r"</t[dh]>", row)))
        require(text(row) == " ".join(filter(None, values)))
        rows.append(values)
    require(text(table) == " ".join(text(r) for r in raw))
    return rows


def fees(rows, council, title, year):
    header, *lines = rows
    notes = ""
    if council == "whangarei":
        require(header == ["", "Amount"])
    else:
        require(header == [title, f"{year}/{year + 1} Fee / Charge (from 1 July {year})"])
        if title in SECTIONS[council][1:3]:
            notes, = lines.pop()
            require(notes.startswith("Notes:") and ("private plan changes" if title.startswith("Other")
                                                     else "processing system fee") in notes)
    items = []
    for name, amount in lines:
        require(name and amount)
        if council == "whangarei":
            require(re.fullmatch(PRICE + r"(?: \(set fee\))?", amount)
                    or amount in ("Actual and reasonable costs", "See Council professional fees")
                    or (title.startswith("Pre-application") and "free of charge*" in amount
                        and "actual and reasonable costs" in amount))
        else:
            require(re.fullmatch(PRICE + r"(?: (?:deposit|fee|per hour)\b.*)?", amount)
                    or amount in ("Time based hourly rate (or part thereof)", "Cost + 20%", "AA rate applicable",
                                  "Time-based hourly rate (per hour or part thereof)")
                    or re.fullmatch(r"(?:Capped at |Two hours free then )" + PRICE
                                    + r"(?: per hour, charged against application when submitted)?", amount))
            if title == SECTIONS[council][0]:
                require("deposit" in amount)
        items.append(dict(item=name, fee=amount))
    require(items)
    return dict(section=title, rows=items, notes=notes)


def parse(page, council, today):
    body = page[page.rfind("<h1"):]
    require(text(body.split("</h1>", 1)[0]) == TITLES[council] and body.count("</html>") == 1
            and "\ufffd" not in body and not re.search(r"""rel\s*=\s*["']?next\b|[?&]page=|load more""", page, re.I))
    tables = list(re.finditer(r"<table\b[^>]*>(.*?)</table>", body, re.S))
    require(len(SECTIONS[council]) == len(tables) == body.count("<table") == body.count("</table>"))
    year = today.year if today.month >= 7 else today.year - 1
    end = year + 1
    intro = text(body[:tables[0].start()])
    tail = text(body[tables[-1].end():].split("<script", 1)[0])
    if council == "whangarei":
        require(f"{year}-{str(end)[-2:]} financial year" in intro and "GST inclusive (unless otherwise stated)" in intro)
        general = intro[:intro.index("These links jump")].strip()
        require("DEPOSITS unless otherwise stated" in general and "final processing fee" in general
                and "Mileage" in general)
        final = tail[:tail.index("Share Print")].strip()
        require("Hearings required" in final and "actual cost" in final and "final fee" in final
                and "interim invoice" in final)
    else:
        require(f"GST inclusive and apply from 1 July {year} to 30 June {end}" in intro)
        general = intro[intro.index("Costs for Resource Consents and Other Applications"):]
        require("non-refundable" in general and "additional charges" in general and "hourly rate" in general)
        final = tail
        require(final.startswith("Note: Applicants") and "remission" in final and "appeal" in final
                and final.endswith("1991)."))
    results = []
    pos = 0
    for i, (table, title) in enumerate(zip(tables, SECTIONS[council], strict=True)):
        before = text(body[pos:table.start()])
        pos = table.end()
        if council == "whangarei":
            require(before.endswith(title))
            if i == 3:
                note = before[:-len(title)].strip()
                require(note.startswith("*") and "first meeting" in note and "third parties" in note)
                results[-1]["notes"] = note
            elif i:
                require(before == title)
        else:
            require(i == 0 or not before)
        results.append(fees(cells(table[1]), council, title, year))
    if council == "whangarei":
        require("notification" in results[1]["rows"][0]["item"])
    return f"{year}/{end}", general, final, results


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
        latest, general, final, fees = parse(page, args.council, datetime.now(NZ).date())
        meta = provenance(url, owner, latest_data=latest, licence=f"© {owner}. Personal non-commercial use.")
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees), paging_complete=True,
                    fee_rows=sum("item" in line for group in fees for line in group["rows"]),
                    general_notes=general, final_notes=final, warning=WARNING)
        if args.council == "whangarei":
            meta["warning"] += " The public notification note is conditional on the advance already paid. Do not infer a balance."
        return result_envelope(fees, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except (ValueError, IndexError):
        return error_envelope(6, "Missing, changed or out-of-period resource consent fees. Charges unknown.", provenance(url, owner))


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
            for line in group["rows"]:
                print(" | ".join(f"{key}: {value}" for key, value in line.items()))
            if group.get("notes"):
                print(group["notes"])
        print(meta["final_notes"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
