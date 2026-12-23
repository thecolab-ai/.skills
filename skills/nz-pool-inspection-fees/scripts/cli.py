#!/usr/bin/env python3
"""Read one NZ council's residential pool inspection fees."""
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
        "https://www.wdc.govt.nz/Council/Council-documents/Fees-and-Charges/Swimming-Pool-Spa-Barrier-Inspections-Fees"),
    "tasman": ("Tasman District Council",
        "https://www.tasman.govt.nz/my-property/building-and-alteration/swimming-pools"),
    "kapiti": ("Kāpiti Coast District Council",
        "https://www.kapiticoast.govt.nz/services/fees-and-charges/regulatory-and-compliance-fees/building-consent-fees/"),
}


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def require(valid):
    if not valid:
        raise ValueError("Incomplete, changed or out-of-period pool inspection schedule. Fees unknown.")


def table_rows(table):
    rows = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S)
        require(cells and len(cells) == len(re.findall(r"<t[dh]\b", row)) == len(re.findall(r"</t[dh]>", row)))
        rows.append([clean(cell) for cell in cells])
    require(rows and len(rows) == table.count("<tr") == table.count("</tr>"))
    return rows


def parse(page, council, today):
    require(page.count("</html>") == 1 and not re.search(r"""rel\s*=\s*["']?next\b""", page, re.I))
    year = today.year if today.month >= 7 else today.year - 1
    short = str(year + 1)[-2:]
    period = f"{year}/{short}"
    updated = None
    tables = re.findall(r"<table\b.*?</table>", page, re.S)
    require(len(tables) == page.count("<table") == page.count("</table>"))
    marker = {"whangarei": "First inspection of pool barrier", "tasman": "Swimming Pool Audit Fee",
              "kapiti": "Residential Pool Fencing"}[council]
    table, = [t for t in tables if marker in clean(t)]
    header, *rows = table_rows(table)
    intro = clean(page.split("<table", 1)[0])
    money = r"\$[0-9]+\.[0-9]{2}"
    if council == "whangarei":
        require(header == ["", "Amount"] and f"{year}-{short} financial year" in intro
                and "GST inclusive (unless otherwise stated)" in intro)
        require([r[0] for r in rows] == ["Administration of empty pools (admin)",
                "Certificate of acceptance of building consent for pool barriers recorded on Council’s register",
                "First inspection of pool barrier", "Follow-up inspections"])
        rows = rows[2:]
        patterns = [money, "Direct recovery of actual cost for each inspection with time recovered at "
                    + money + " per hour"]
        note = "GST inclusive unless otherwise stated. Includes spa pool barriers."
    elif council == "tasman":
        period = f"From 1 July {year}"
        require(header == ["Building Assurance", f"Charges from 1 July {year} incl. GST"]
                and "Council Pool inspections are charged on a per hour basis" in intro)
        rows = [r for r in rows if r[0].startswith("Swimming Pool ")]
        require([r[0] for r in rows] == ["Swimming Pool Audit Fee",
                "Swimming Pool Re-inspection Fee (calculated in 15-minute intervals)",
                "Swimming Pool Cancellation Fee (includes when access is denied)",
                "Swimming Pool Audit conducted by IQPI lodgement"])
        patterns = [money + " plus hourly rate if time exceeded", money + "/hr", money, money + "/hr"]
        note = ("GST inclusive. Council describes inspections as hourly. The audit row lists a fee plus "
                "extra time without specifying included time or the extra rate. IQPI fee is for lodgement.")
    else:
        require(header == ["Residential Pool Fencing", f"{period} Fee"])
        stamp, = re.findall(r'<div class="pdate">Updated ([^<]+)</div>', page)
        revision = datetime.strptime(stamp, "%d %B %Y").date()
        require(revision <= today)
        updated = revision.isoformat()
        require([r[0] for r in rows] == ["Compliance inspection fee (per hour)",
                "Administration fee (per hour)",
                "Non-cancellation inspection charge - (less than 24 hours’ notice) fixed fee"])
        patterns = [r"\$[0-9]+"] * len(rows)
        note = "GST treatment unspecified on this page."
    fees = []
    for (label, amount), pattern in zip(rows, patterns, strict=True):
        require(re.fullmatch(pattern, amount))
        fees.append({"charge": label, "fee_nzd": amount})
    return period, fees, note, updated


def normalise(value):
    name = value.strip().casefold().replace("ā", "a")
    return "kapiti" if name == "kapiti coast" else name


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES,
                        type=normalise)
    parser.add_argument("--json", action="store_true")
    owner, url = SOURCES["whangarei"]
    try:
        args = parser.parse_args(argv)
        owner, url = SOURCES[args.council]
        page = nzfetch.fetch_text(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=1500000)
        period, fees, note, updated = parse(page, args.council, datetime.now(NZ).date())
        meta = provenance(url, owner, latest_data=period, licence=f"© {owner}. See source reuse conditions in SKILL.md.")
        meta.update(currency="NZD", timezone="Pacific/Auckland", total=len(fees), returned=len(fees),
                    page_updated=updated, paging_complete=True, conditions=note,
                    scope="Pool inspection charges only. Other fees may apply.")
        return result_envelope(fees, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify pool inspection fees: {exc}", provenance(url, owner))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(m["licence"], m["latest_data"], "(NZ)")
        print(m["total"], "fees in NZD.", m["scope"], m["conditions"])
        if m["page_updated"]:
            print("Page updated", m["page_updated"])
        for row in data["results"]:
            print(row["charge"], row["fee_nzd"], sep=" | ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
