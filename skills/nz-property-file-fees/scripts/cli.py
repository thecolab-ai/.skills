#!/usr/bin/env python3
"""Read one NZ council's published property file fee schedule."""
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
    "tasman": ("Tasman District Council", "https://www.tasman.govt.nz/my-property/property-information/viewing-a-property-file"),
    "mackenzie": ("Mackenzie District Council", "https://www.mackenzie.govt.nz/rates-building-and-property/property-file-requests"),
    "tauranga": ("Tauranga City Council",
                 "https://www.tauranga.govt.nz/building-and-development/building-and-resource-consents/"
                 "before-you-start-a-building-project/property-information/property-files"),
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
        raise ValueError("Incomplete or changed property file fee schedule. Charges unknown.")


def rows(table):
    result = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
        require(len(cells) == len(re.findall(r"<t[dh]\b", row)))
        result.append([text(c) for c in cells])
    require(result and len(result) == table.count("<tr"))
    return result


def charges(data, labels):
    require(len(data) == len(labels))
    fees = []
    for (item, value), label in zip(data, labels):
        require(item.startswith(label) and re.fullmatch(r"\$[0-9]+\.[0-9]{2}", value))
        fees.append({"item": item, "amount_nzd": value[1:]})
    return fees


def parse(page, council, today):
    title = {"tasman": "Requesting a property file", "mackenzie": "Property file requests",
             "tauranga": "Property files"}[council]
    titles = [h for h in re.finditer(r"<h1\b[^>]*>(.*?)</h1>", page, re.S) if text(h[1]) == title]
    require(page.count("</html>") == 1 and not re.search(r"""rel\s*=\s*["']?next\b""", page, re.I))
    body = page[titles[-1].end():]
    content = text(re.sub(r"<(script|style)\b.*?</\1>", "", body, flags=re.S))
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", body, re.S)
    require(len(tables) == body.count("<table") == body.count("</table>"))
    year = today.year if today.month >= 7 else today.year - 1
    if council == "tasman":
        first, second, schedule = map(rows, tables)
        i = schedule.index(["Property Files – access to Council records"])
        j = schedule.index(["General Property Enquiries"])
        require(first == second == schedule[i+1:j]
                and schedule[0] == ["Property Information", f"Charges from 1 July {year} incl. GST"]
                and f"from 1 July {year} the following fees apply to all requests" in content
                and "agreed bulk users" in first[-1][0])
        fees = charges(first, ["Files sent via Sharefile (per file)", "Homeowners discount (per file)",
                               "Frequent user discount (per file)"])
        backlog, = re.findall(r"due to high volumes and significant backlogs, these are currently taking "
                              r"around \d+ working days to complete\.", content)
        normal, = re.findall(r"Once proof of payment has been received, please allow [0-9–-]+ working days "
                             r"for our team to prepare and send the property file\.", content)
        modified, = re.findall(r"Last modified: (\d+ \w+ \d{4}, \d{2}:\d{2})", content)
        return f"{year}-07-01", fees, ["Page last modified " + modified + " (local time).",
            "GST included. Discount amounts as labelled. Net price unknown.",
            "Backlog notice: " + backlog, normal, "Published timeframes differ. Actual wait unknown."]
    if council == "mackenzie":
        table, = tables
        header, *data = rows(table)
        period = f"{year}/{str(year+1)[-2:]}"
        require(header == ["", "Fees " + period] and "WeTransfer" in content
                and "may incur a second charge" in content and "actual costs involved" in content
                and "paid in advance" in content)
        fees = charges(data, ["Viewing of property files by property owners – fee per property",
                              "Viewing of property files by non-property owners – fee per property",
                              "Flashcard (USB) – if requested"])
        access, = re.findall(r"You have \w+ days to access the information\.", content)
        waits = []
        for town in ("Fairlie", "Twizel"):
            wait, = re.findall(rf"there is a \d+-day turnaround to view a property file in {town}\.", content)
            waits.append(town + ": " + wait)
        return period, fees, ["GST treatment unknown. Other actual costs and advance payment may apply.",
                              "WeTransfer. " + access + " A new request after expiry may incur a second charge.",
                              *waits, "Day type unspecified."]
    section, = re.findall(r"Fees and delivery (.*?) How to open your property file", content)
    fee, = re.findall(r"Property files cost (\$[0-9]+\.[0-9]{2}) \(incl\. GST\)\.", section)
    wait, = re.findall(r"They are delivered via email and take [\w-]+ working days to compile\.", section)
    expiry, = re.findall(r"The link is valid for \d+ days\.", section)
    require(section.count("$") == 1 and "Property files are not available in paper form." in section)
    return None, charges([["Property file", fee]], ["Property file"]), [
        "GST included. Effective date and freshness unknown.", wait, expiry, "No paper copies."]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES,
                        type=lambda s: s.strip().casefold())
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["tasman"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        page = nzfetch.fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1_500_000)
        latest, fees, notes = parse(page, args.council, datetime.now(NZ).date())
        meta = provenance(url, owner, latest_data=latest, licence=f"© {owner}. Personal non-commercial use.")
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees), paging_complete=True,
                    latest_data_kind={"tasman": "effective from", "mackenzie": "fee year",
                                      "tauranga": "date unknown"}[args.council],
                    conditions=notes)
        return result_envelope(fees, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except (ValueError, IndexError):
        return error_envelope(6, "Missing, changed or out-of-period property file fees. Charges unknown.", provenance(url, owner))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{meta['licence']} property file fees, {meta['latest_data_kind']} {meta.get('latest_data') or ''} (NZ)")
        print(f"{meta['total']} property file entries · NZD · full schedule shown")
        for row in data["results"]:
            print(f"NZD {row['amount_nzd']}  {row['item']}")
        for note in meta["conditions"]:
            print(note)
        print(f"{meta['source_url']} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
