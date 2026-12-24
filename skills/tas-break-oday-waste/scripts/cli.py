#!/usr/bin/env python3
"""Read Break O’Day Council's waste transfer station directory."""
import unicodedata
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch

HOST = "www.bodc.tas.gov.au"
URL = "https://www.bodc.tas.gov.au/property/waste/"
OWNER = "Break O’Day Council"
NOTICE = ("Regular hours in Australia/Hobart. Current opening, unlisted holiday changes, "
          "fees, unlisted materials and payment methods unknown. Page may be outdated.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def listed(block):
    items = re.findall(r"<li>(.*?)</li>", block, re.S)
    if not items or len(items) != block.count("<li"):
        raise ValueError("Missing or changed station list")
    return [clean(item) for item in items]


def materials(cell):
    items = [clean(p) for p in re.split(r"</?p>|<br\s*/?>", cell)]
    if not any(items):
        raise ValueError("Missing waste list")
    return list(filter(None, items))


def parse(page, now):
    if ("</html>" not in page or "\ufffd" in page or
            re.search(r"""rel=['"]next|page-numbers|load more""", page, re.I)):
        raise ValueError("Incomplete or paged waste directory")
    empty_page.no_next_page(page)
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp)
    if modified.tzinfo is None or modified > now:
        raise ValueError("Unverified page revision")
    block, = re.findall(r'<div id="tab-2">(.*?)</div>', page, re.S)
    if ("six Waste Transfer Stations" not in block or block.count("<ul") != 2 or
            block.count("<table") != 1 or not re.search(r"EFTPOS facilities are available at the following waste transfer stations:</p>\s*<ul>", block)):
        raise ValueError("Changed station directory")
    places, payments = re.findall(r"<ul>(.*?)</ul>", block, re.S)
    stations = {}
    for entry in listed(places):
        town, detail = entry.split(", ", 1)
        location, hours = detail.split(" OPEN ")
        if (not town or town in stations or not location or
                len(re.findall(r"\d(?:am|pm)", hours, re.I)) < 2):
            raise ValueError("Duplicate or incomplete station")
        stations[town] = dict(town=town, location=location.removesuffix(" –"), hours=hours, eftpos=None)
    eftpos = listed(payments)
    if len(stations) != 6 or len(eftpos) != len(set(eftpos)) or not set(eftpos) <= stations.keys():
        raise ValueError("Station and EFTPOS lists disagree")
    for town in eftpos:
        stations[town]["eftpos"] = True

    table, notices = block.split("</table>")
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if len(rows) != 7 or len(rows) != table.count("<tr") or table.count("<td") != 3 * len(rows):
        raise ValueError("Incomplete acceptance table")
    header, *records = [re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S) for row in rows]
    if list(map(clean, header)) != ["WTS", "ACCEPTED", "NOT ACCEPTED"]:
        raise ValueError("Changed waste headings")
    for name, accepted, excluded in records:
        town = clean(name)
        if town not in stations or "accepted" in stations[town]:
            raise ValueError("Unmatched station name")
        stations[town].update(accepted=materials(accepted), not_accepted=materials(excluded))
    if "Tyres with Rims" not in clean(notices) or "remove the rim" not in clean(notices):
        raise ValueError("Changed tyre notice")
    return stamp, clean(notices), list(stations.values()), (now - modified).days > 366


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--town", help="exact station town, ignoring case")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True)
        stamp, notices, rows, old = parse(page, datetime.now(timezone.utc))
        results = [r for r in rows if args.town is None or plain(r["town"]) == plain(args.town)]
        if not results:
            raise Invalid("Unknown station. Choose " + ", ".join(r["town"] for r in rows))
        meta = provenance(URL, OWNER, latest_data=stamp, licence="© Break O’Day Council. Personal use only.")
        meta.update(listed=len(rows), returned=len(results), paging_complete=True, timezone="Australia/Hobart",
                    station_notices=notices, warning=NOTICE)
        if old:
            meta["warning"] += " Page last updated over 366 days ago."
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify waste stations: {exc}", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["licence"], URL, "retrieved", m["retrieved_at"], "page updated", m["latest_data"])
        print(m["returned"], "of", m["listed"], m["warning"])
        print("Council notice |", m["station_notices"])
        for r in data["results"]:
            print(r["town"], r["location"], r["hours"], "EFTPOS listed" if r["eftpos"] else "EFTPOS unknown", sep=" | ")
            print("Accepted |", " | ".join(r["accepted"]))
            print("Not accepted |", " | ".join(r["not_accepted"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
