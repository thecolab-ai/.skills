#!/usr/bin/env python3
"""Read 2degrees standard prepay rates for use in New Zealand."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch
from nztime import NZ

URL = "https://www.2degrees.nz/termsofuse/personal/plan-terms/prepay-plan-terms"
PUBLISHER = "2degrees"
LICENCE = "© Two Degrees Mobile Limited. Own non-commercial use only without written permission."
def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def visible_text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def parse(page, today):
    if page.count("</html>") != 1 or re.search(r'rel=["\x27]next', page, re.I):
        raise ValueError("Missing or incomplete 2degrees terms")
    stamps = re.findall(r'Article last updated on <time datetime="([^"]+)">([^<]+)</time>', page)
    dates = re.findall(r"^1\.1\. These Plan terms apply from (.+?) to all 2degrees Prepay Plans\.$",
                       "\n".join(visible_text(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", page, re.S)), re.M)
    if len(stamps) != 1 or len(dates) != 1:
        raise ValueError("Missing or repeated article dates")
    updated = datetime.strptime(stamps[0][1], "%d %B %Y").date()
    effective = datetime.strptime(dates[0], "%d %B %Y").date()
    if not effective <= updated <= today or not stamps[0][0].startswith(updated.isoformat() + "T"):
        raise ValueError("Inconsistent or future terms")
    sections = re.findall(r"<strong>STANDARD RATES</strong></p>(.*?)<table\b[^>]*>(.*?)</table>", page, re.S)
    if len(sections) != 1:
        raise ValueError("Missing or repeated standard rate table")
    intro, table = sections[0]
    conditions = [visible_text(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", intro, re.S)]
    if (len(conditions) != 3 or not conditions[0].startswith("5.1.") or "not when roaming" not in conditions[0]
            or not conditions[1].startswith("5.2.") or "rounded" not in conditions[1]
            or not conditions[2].startswith("5.3.") or "per session" not in conditions[2]
            or "Visitor SIM" not in conditions[2]):
        raise ValueError("Missing scope, rounding or SIM conditions")
    headers = [visible_text(h) for h in re.findall(r"<th>(.*?)</th>", table, re.S)]
    blocks = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if (headers != ["Service", "Rate (incl. GST)"] or table.count("<tr") != len(blocks)
            or table.count("<td") != 2 * (len(blocks) - 1) or "</tbody>" not in table):
        raise ValueError("Unexpected columns or incomplete rate table")
    rows = []
    services = set()
    for block in blocks[1:]:
        cells = [visible_text(c) for c in re.findall(r"<td>(.*?)</td>", block, re.S)]
        if len(cells) != 2 or not all(cells) or cells[0] in services:
            raise ValueError("Missing or repeated service or rate")
        name, rate = cells
        if not re.fullmatch(r"Free|No charge|\$[0-9]+\.[0-9]{2} per (?:minute|call|SMS|MMS|MB)", rate):
            raise ValueError("Invalid standard charge or unit")
        units = {"Mobile data": "MB", "SMS to any destination": "SMS", "MMS to any destination": "MMS"}
        if name in units and not rate.endswith(" per " + units[name]):
            raise ValueError("Unexpected charge unit")
        services.add(name)
        rows.append(dict(service=name, rate=rate))
    # These four distinct services cannot be covered by broad category checks.
    for pattern in (r"^Calls to 0868\b", r"\bSMS to 233\b", r"^Spark Meet Me 083032\b",
                    r"^Spark Meet Me Collect 083033\b"):
        if sum(bool(re.search(pattern, name)) for name in services) != 1:
            raise ValueError("Missing or repeated service number")
    for prefix in ("Voice call to Canada", "Voice call to rest", "018 ", "Customer Care",
                   "Tollfree", "Spark Voicemail", "Satellite calls", "Satellite texts"):
        if not any(name.startswith(prefix) for name in services):
            raise ValueError("Missing service category")
    if (not rows or not rows[0]["service"].startswith("Voice call to NZ")
            or not rows[-1]["service"].startswith("Emergency Services")
            or not {"Mobile data", "SMS to any destination", "MMS to any destination",
                    "Data associated with MMS", "Call to your voicemail"} <= services):
        raise ValueError("Incomplete standard service list")
    return rows, conditions, effective, updated


def lookup(argv, today=None):
    today = today or datetime.now(NZ).date()
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--service", help="Case-insensitive text in a service name, default all rows")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.service) if args.service is not None else ""
        if args.service is not None and not term:
            raise Invalid("Supply service text or omit --service")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.2degrees.nz"}, timeout=15, max_bytes=500_000)
        rows, notes, effective, updated = parse(page, today)
        results = [r for r in rows if term in plain(r["service"])]
        if not results:
            raise Invalid("No matching standard rate. Omit --service to list all.")
        meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=updated.isoformat())
        meta.update(total=len(rows), returned=len(results), paging_complete=True, conditions=notes,
                    terms_from=effective.isoformat(), timezone="Pacific/Auckland", currency="NZD",
                    gst_included=True)
        if (today - updated).days > 365:
            meta["warning"] = "Terms page over a year old. Current charges unknown."
        return result_envelope(results, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        else:
            code = 6
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        return error_envelope(code, message, provenance(URL, PUBLISHER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"2degrees NZ prepay | {meta['returned']} of {meta['total']} | NZD including GST")
        print("Terms from", meta["terms_from"])
        if meta.get("warning"):
            print(meta["warning"])
        for row in data["results"]:
            print(row["service"], "|", row["rate"])
        for note in meta["conditions"]:
            print("-", note)
        print(f"{meta['source_url']} | Updated {meta['latest_data']} | Retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
