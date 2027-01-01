#!/usr/bin/env python3
"""Read one NZ council's published property file fee schedule."""
import argparse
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
    "tasman": ("Tasman District Council", "https://www.tasman.govt.nz/my-property/property-information/viewing-a-property-file"),
    "mackenzie": ("Mackenzie District Council", "https://www.mackenzie.govt.nz/rates-building-and-property/property-file-requests"),
    "tauranga": ("Tauranga City Council",
                 "https://www.tauranga.govt.nz/building-and-development/building-and-resource-consents/"
                 "before-you-start-a-building-project/property-information/property-files"),
}

# The rel attribute can contain several space-separated link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])""", re.I)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(markup):
    markup = re.sub(r"<(?:del|s|strike)\b[^>]*>", " [withdrawn] ", markup, flags=re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def require(valid):
    if not valid:
        raise ValueError("Incomplete or changed property file fee schedule. Charges unknown.")


def rows(table):
    result = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
        complete = len(cells) == len(re.findall(r"<t[dh]\b", row)) and "line-through" not in row.lower()
        result.append([text(c) for c in cells] if complete else [])
    require(result and len(result) == table.count("<tr"))
    return result


def charges(data, labels, skipped, copies=()):
    # Match each fee across the tables by label so an extra row cannot shift the amounts.
    tables = []
    for table in (data, *copies):
        # A missing fee invalidates that label across the copies, not its neighbours.
        require(table)
        matched = {}
        for i, row in enumerate(table, 1):
            item = row[0] if row else ""
            label = next((name for name in labels if plain(item).startswith(plain(name))), None)
            if label:
                matched[label] = row if label not in matched else []
            elif len(table) > len(labels):
                extra = item or f"Unnamed fee row {i}"
                if extra not in skipped:
                    skipped.append(extra)
        tables.append(matched)
    fees = []
    for label in labels:
        row = tables[0].get(label, [])
        if (len(row) != 2
                or not re.fullmatch(r"\$[0-9]+\.[0-9]{2}", row[1])
                or any(table.get(label) != row for table in tables[1:])
                or label.startswith("Frequent user") and "agreed bulk users" not in row[0]):
            skipped.append(label)
            continue
        fees.append({"item": row[0], "amount_nzd": row[1][1:]})
    require(fees)
    return fees


def parse(page, council, today, skipped):
    title = {"tasman": "Requesting a property file", "mackenzie": "Property file requests",
             "tauranga": "Property files"}[council]
    titles = [h for h in re.finditer(r"<h1\b[^>]*>(.*?)</h1>", page, re.S) if text(h[1]) == title]
    require(page.count("</html>") == 1 and not NEXT_LINK.search(page))
    body = page[titles[-1].end():]
    content = text(re.sub(r"<(script|style)\b.*?</\1>", "", body, flags=re.S))
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", body, re.S)
    require(len(tables) == body.count("<table") == body.count("</table>"))
    year = today.year if today.month >= 7 else today.year - 1
    if council == "tasman":
        first, second, schedule = map(rows, tables)
        i, = [k for k, row in enumerate(schedule) if len(row) == 1
              and plain(row[0]) == plain("Property Files – access to Council records")]
        j = schedule.index(["General Property Enquiries"])
        require(schedule[0] == ["Property Information", f"Charges from 1 July {year} incl. GST"]
                and f"from 1 July {year} the following fees apply to all requests" in content)
        fees = charges(first, ["Files sent via Sharefile (per file)", "Homeowners discount (per file)",
                               "Frequent user discount (per file)"], skipped, (second, schedule[i+1:j]))
        backlog, = re.findall(r"due to high volumes and significant backlogs, these are currently taking "
                              r"around \d+ working days to complete\.", content)
        normal, = re.findall(r"Once proof of payment has been received, please allow \d+(?:[-–—]\d+)? working days "
                             r"for our team to prepare and send the property file\.", content)
        modified, = re.findall(r"Last modified: (\d+ \w+ \d{4}, \d{2}:\d{2})", content)
        notes = ["Page last modified " + modified + " (local time).",
                 "GST included. Discount amounts as labelled. Net price unknown.",
                 "Backlog notice: " + backlog, normal, "Published timeframes differ. Actual wait unknown."]
        if "fees apply to all requests, including the property owner" in content:
            notes.append("Charges also apply to property owners.")
        if "proof of payment by way of receipt or screenshot" in content:
            notes.append("Proof of payment can be a receipt or screenshot.")
        return f"{year}-07-01", fees, notes
    if council == "mackenzie":
        table, = tables
        header, *data = rows(table)
        period = f"{year}/{str(year+1)[-2:]}"
        require(header == ["", "Fees " + period] and "WeTransfer" in content
                and "may incur a second charge" in content and "actual costs involved" in content
                and "paid in advance" in content)
        fees = charges(data, ["Viewing of property files by property owners – fee per property",
                              "Viewing of property files by non-property owners – fee per property",
                              "Flashcard (USB) – if requested"], skipped)
        access, = re.findall(r"You have \w+ days to access the information\.", content)
        waits = []
        for town in ("Fairlie", "Twizel"):
            wait, = re.findall(rf"there is a \d+[-–—]day turnaround to view a property file in {town}\.", content)
            waits.append(town + ": " + wait)
        notes = ["GST treatment unknown. Other actual costs and advance payment may apply.",
                 "WeTransfer. " + access + " A new request after expiry may incur a second charge.",
                 *waits, "Day type unspecified."]
        if "a new request will have to be made" in content:
            notes.append("A new request is required if the access window is missed.")
        if all(key in content for key in ("put in writing", "Valuation number of property",
                                           "Physical address of property", "Proof of payment of our fee")):
            notes.append("Written requests require the valuation number, physical address and proof of payment.")
        if "arrangements for you to view the file online in one of our offices" in content:
            notes.append("In-office online viewing can be arranged for electronic access problems.")
        return period, fees, notes
    section, = re.findall(r"Fees and delivery (.*?) How to open your property file", content)
    fee, = re.findall(r"Property files cost (\$[0-9]+\.[0-9]{2}) \(incl\. GST\)\.", section)
    wait, = re.findall(r"They are delivered via email and take [\w-]+ working days to compile\.", section)
    expiry, = re.findall(r"The link is valid for \d+ days\.", section)
    require(section.count("$") == 1 and "Property files are not available in paper form." in section)
    notes = ["GST included. Effective date and freshness unknown.", wait, expiry, "No paper copies."]
    if "link to download your property file via secure FTP" in section:
        notes.append("Email contains a secure FTP download link.")
    if "All associated cross-lease properties and unit title property information will be provided" in content:
        notes.append("The council includes associated cross-lease and unit title property information.")
    return None, [{"item": "Property file", "amount_nzd": fee[1:]}], notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES, type=plain)
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["tasman"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1_500_000)
        if final != url:
            raise ValueError("Unexpected redirect")
        page = raw.decode("utf-8")
        skipped = []
        latest, fees, notes = parse(page, args.council, datetime.now(NZ).date(), skipped)
        meta = provenance(url, owner, latest_data=latest, licence=f"© {owner}. Personal non-commercial use.")
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees), paging_complete=True,
                    latest_data_kind={"tasman": "effective from", "mackenzie": "fee year",
                                      "tauranga": "date unknown"}[args.council],
                    conditions=notes, skipped=len(skipped), skipped_items=skipped)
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
        print(f"{meta['total']} property file entries · NZD")
        for row in data["results"]:
            print(f"NZD {row['amount_nzd']}  {row['item']}")
        if meta["skipped"]:
            print("Skipped", meta["skipped"], *meta["skipped_items"], sep=" | ")
        for note in meta["conditions"]:
            print(note)
        print(f"{meta['source_url']} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
