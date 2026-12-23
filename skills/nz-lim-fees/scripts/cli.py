#!/usr/bin/env python3
"""Read one NZ council's published Land Information Memorandum fee schedule."""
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
    "upper-hutt": ("Upper Hutt City Council", "https://www.upperhutt.govt.nz/council/fees-and-charges/LIM"),
    "whangarei": ("Whangārei District Council",
                  "https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Land-Information-Memorandum-LIM-Fees"),
    "horowhenua": ("Horowhenua District Council",
                   "https://www.horowhenua.govt.nz/Services/Building-Planning-Services/Land-Information-Memorandum-LIM"),
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def require(valid):
    if not valid:
        raise ValueError("Incomplete or changed LIM fee schedule. Charges unknown.")


def rows(table):
    result = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
        require(len(cells) == len(re.findall(r"<t[dh]\b", row)))
        result.append([text(c) for c in cells])
    require(result and len(result) == table.count("<tr"))
    return result


def charge(row, label, size=2, group=None):
    require(len(row) == size and row[0].startswith(label) and all(row)
            and re.fullmatch(r"\$[0-9]+\.[0-9]{2}", row[-1]))
    return dict(item=(group + " — " if group else "") + " ".join(row[:-1]), amount_nzd=row[-1][1:])


def parse(page, council, today):
    start = re.search(r"<h1\b[^>]*>Land Information Memorandum \(LIM\)[^<]*</h1>", page)
    require(start and "</html>" in page and 'rel="next"' not in page)
    body = page[start.end():]
    tables = list(re.finditer(r"<table\b[^>]*>(.*?)</table>", body, re.S))
    require(tables and len(tables) == body.count("<table") == body.count("</table>"))
    intro = text(body[:tables[0].start()])
    year = today.year if today.month >= 7 else today.year - 1
    effective = f"1 July {year}"
    groups = [rows(t[1]) for t in tables]
    notes = []
    if council == "upper-hutt":
        require(f"GST inclusive and are effective from {effective}." in intro
                and "the actual costs will be charged" in intro)
        minimum, hourly, cancellation = groups
        require([len(g) for g in groups] == [4, 2, 2]
                and minimum[0] == ["Minimum fee", ""] and hourly[0] == ["Additional charges per hour", ""]
                and cancellation[0] == ["Cancellation fee"] and len(cancellation[1]) == 2
                and "cancel" in cancellation[1][0] and "refunded" in cancellation[1][1]
                and len(minimum[3]) == 1 and "printing" in minimum[3][0]
                and "per hour" in hourly[1][1])
        fees = [charge(minimum[1], "Residential/rural minimum fee"),
                charge(minimum[2], "Commercial/industrial minimum fee"),
                charge(hourly[1], "Technical officer time", 3)]
        notes = ["GST inclusive. Higher actual costs are charged.", minimum[3][0], " ".join(cancellation[1])]
        latest = f"{year}-07-01"
    elif council == "whangarei":
        latest = f"{year}-{str(year+1)[-2:]}"
        require(f"{latest} financial year" in intro and "GST inclusive (unless otherwise stated)" in intro
                and "instalments only" in intro and "additional processing fees charged on a time basis" in intro
                and [len(g) for g in groups] == [2, 2, 3] and all(g[0] == ["", "Amount"] for g in groups))
        labels = ["Residential and lifestyle", "Commercial, industrial and rural", "Miscellaneous"]
        for i, t in enumerate(tables):
            before = body[tables[i-1].end() if i else 0:t.start()]
            headings = re.findall(r"<h2\b[^>]*>(.*?)</h2>", before, re.S)
            require(headings and text(headings[-1]) == labels[i])
        fees = [charge(groups[0][1], "Lifestyle blocks", group=labels[0]),
                charge(groups[1][1], "Large property files", group=labels[1]),
                charge(groups[2][1], "Hard copy"), charge(groups[2][2], "LIM – cancellation")]
        notes = ["GST inclusive unless otherwise stated. Instalments only. Additional processing time may be charged."]
    else:
        table, = groups
        card = re.search(r"From \d+ \w+ \d{4}, a [\d.]+% convenience fee applies when paying by credit or debit card\.", intro)
        require(len(table) == 5 and table[0] == ["", f"{year}/{year+1} Fees (from {effective})"]
                and len(table[4]) == 1 and "printing" in table[4][0] and card
                and all("working days" in row[0] for row in table[1:3])
                and "Any costs above the standard processing fee" in text(body[tables[0].end():]))
        fees = [charge(table[1], "Land Information Memorandum (LIM) - Urban Residential"),
                charge(table[2], "Land Information Memorandum (LIM) - Commercial / Industrial / Rural / Rural Residential"),
                charge(table[3], "Support service administration fee (hourly rate)")]
        notes = ["GST treatment unknown. Costs above the standard fee may apply.", table[4][0], card[0]]
        latest = f"{year}-07-01"
    return latest, fees, notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES,
                        type=lambda s: s.strip().casefold().replace("ā", "a").replace(" ", "-"))
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["upper-hutt"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        page = nzfetch.fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1_500_000)
        latest, fees, notes = parse(page, args.council, datetime.now(NZ).date())
        meta = provenance(url, owner, latest_data=latest, licence=f"© {owner}. Personal non-commercial use.")
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees), paging_complete=True,
                    latest_data_kind="financial year" if args.council == "whangarei" else "effective from",
                    conditions=notes)
        return result_envelope(fees, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except (ValueError, IndexError):
        return error_envelope(6, "Missing, changed or out-of-period LIM fees. Charges unknown.", provenance(url, owner))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{meta['licence']} LIM fees, {meta['latest_data_kind']} {meta['latest_data']} (NZ)")
        print(f"{meta['total']} charges · all NZD fee rows on this page")
        for row in data["results"]:
            print(f"NZD {row['amount_nzd']}  {row['item']}")
        for note in meta["conditions"]:
            print(note)
        print(f"{meta['source_url']} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
