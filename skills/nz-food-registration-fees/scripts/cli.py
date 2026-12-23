#!/usr/bin/env python3
"""Read one NZ council's published food business fee schedule."""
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
                  "https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Food-Premises-Fees"),
    "horowhenua": ("Horowhenua District Council",
                   "https://www.horowhenua.govt.nz/Services/Business-Services/Environmental-Health-Fees-Charges"),
    "tasman": ("Tasman District Council", "https://www.tasman.govt.nz/my-council/fees-and-charges"),
}
TITLES = {"whangarei": "Food premises fees and charges", "horowhenua": "Environmental Health - Fees & Charges",
          "tasman": "Fees and charges"}
WARNING = ("GST inclusive unless stated. Prices can change within the year. Last revision time and "
           "individual cost unknown. Unlisted levies and extras are unknown. Keep all units and conditions.")
SECTIONS = ["Registration – food control plan", "Registration – national programmes", "Amendment to registration",
            "Verification of food control plan", "Verification of national programme",
            "Compliance and monitoring", "Fees and charges under the Food Businesses Grading Bylaw 2016"]


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(condition):
    if not condition:
        raise ValueError("Unexpected food fee table")


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def rows(table):
    raw = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    require(raw and len(raw) == table.count("<tr") == table.count("</tr>") and text(table) == text(" ".join(raw)))
    result = []
    for row in raw:
        cells = re.findall(r"<(td|th)\b([^>]*)>(.*?)</\1>", row, re.S)
        require(len(cells) == len(re.findall(r"<t[dh]\b", row)) and "rowspan" not in row)
        require(len(cells) == (1 if 'colspan="2"' in row else 2) and (len(cells) == 1 or "colspan" not in row))
        require(text(row) == text(" ".join(c[2] for c in cells)))
        result.append([text(c[2]) for c in cells])
    return result


def group(section, entries, conditions="", *, anchors=()):
    lines = []
    money = r"\$\d+\.\d{2}"
    extras = (r"(?: fixed fee| per (?:hour|visit|pack)|/hr| \(\+ " + money +
              r"(?:/hr over 60 minutes| per each additional site \(for multi-site registrations\))\))?")
    for item, amount in entries:
        require(item and "$" not in item and (re.fullmatch(money + extras, amount)
                or (amount == "Cost + 20%" and "travel outside" in item and "*Applicable" in item)))
        lines.append(dict(item=item, fee=amount))
    require(lines and len({line["item"] for line in lines}) == len(lines))
    require(all(any(a in line["item"] for line in lines) for a in anchors))
    return dict(section=section, conditions=conditions, rows=lines)


def whangarei(body, tables):
    note = text(body[tables[1].end():tables[2].start()])
    require("annual Domestic Food Business Levy" in note)
    groups = []
    for i, (name, table) in enumerate(zip(SECTIONS, tables, strict=True)):
        header, *entries = rows(table[1])
        require(header == [name if i < 5 else "", "Amount"])
        if i >= 5:
            require(text(body[tables[i - 1].end():table.start()]) == name)
        anchors = ()
        if i < 2:
            anchors = ("new registration", "renewal", "Levy", "collection fee", "additional time")
        if i in (3, 4):
            anchors = ("hours", "additional time", "Failure to attend")
        groups.append(group(name, entries, note if i < 2 else "", anchors=anchors))
    return groups


def parse(page, council, today):
    body = page[page.rfind("<h1"):]
    require(text(body.split("</h1>", 1)[0]) == TITLES[council] and body.count("</html>") == 1
            and "\ufffd" not in body and not re.search(r"""rel\s*=\s*["']?next\b""", page, re.I))
    tables = list(re.finditer(r"<table\b[^>]*>(.*?)</table>", body, re.S))
    require(tables and len(tables) == body.count("<table") == body.count("</table>"))
    year = today.year if today.month >= 7 else today.year - 1
    end = year + 1
    intro = text(body[:tables[0].start()])
    if council == "whangarei":
        require(f"{year}-{str(end)[-2:]} financial year" in intro and "GST inclusive (unless otherwise stated)" in intro)
        groups = whangarei(body, tables)
    elif council == "horowhenua":
        require(f"GST inclusive and apply from 1 July {year} to 30 June {end}" in intro)
        table, = [m for m in tables if text(m[1]).startswith("Food Business Fees Under the Food Act 2014")]
        heading, header, *entries = rows(table[1])
        require(heading[1] == "" and header == ["Description", f"{year}/{end} Fees (from 1 July {year})"])
        require(sum(label.startswith("Registering") for label, _ in entries) >= 2
                and sum(label.startswith("Renewing") for label, _ in entries) >= 2)
        groups = [group(heading[0], entries, anchors=("Verification", "travel outside", "Amendment", "Compliance"))]
    else:
        table, = [m for m in tables if text(m[1]).startswith("Environmental Health Charges")
                  and "Food Businesses" in text(m[1])]
        header, title, law, note, *rest = rows(table[1])
        require(header == ["Environmental Health", f"Charges from 1 July {year} incl. GST"])
        require(title == ["Food Businesses"] and len(law) == len(note) == 1
                and "Food Act 2014" in law[0] and "refund fees" in note[0])
        boundary = rest.index(["Other Registered Premises"])
        groups = [group(title[0], rest[:boundary], law[0] + " " + note[0],
                        anchors=("New Template", "Renewal of template", "New National", "Renewal of National",
                                 "Levy", "Verification (audit)", "one week", "48 hours"))]
    return f"{year}/{end}", groups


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
                    fee_rows=sum(len(group["rows"]) for group in fees),
                    warning=WARNING)
        return result_envelope(fees, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except (ValueError, IndexError):
        return error_envelope(6, "Missing, changed or out-of-period food business fees. Charges unknown.", provenance(url, owner))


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
                print(line["item"], "|", line["fee"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
