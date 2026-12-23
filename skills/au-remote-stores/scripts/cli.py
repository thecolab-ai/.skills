#!/usr/bin/env python3
"""Find stores on the NIAA Low-cost Essentials Subsidy Scheme list."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.niaa.gov.au"
URL = (f"https://{HOST}/our-work/health-and-wellbeing/food-security-remote-first-nations-communities/"
       "low-cost-essentials-subsidy-scheme")
OWNER = "National Indigenous Australians Agency"
LICENCE = "© Commonwealth of Australia 2020. CC BY 4.0, tables reformatted. https://www.niaa.gov.au/copyright-disclaimer"
STATES = {"NT": "Northern Territory", "QLD": "Queensland", "WA": "Western Australia", "SA": "South Australia"}
WARNING = ("Dated list only. Current participation is unknown. Stores choose which items to stock. "
           "Prices and availability are unconfirmed.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value)).split())


def parse(page, today):
    if (not page.rstrip().endswith("</html>") or 'rel="next"' in page or "\ufffd" in page
            or f'<link rel="canonical" href="{URL}"' not in page
            or "The stores listed below are enrolled to the Code and the Scheme." not in text(page)):
        raise ValueError("Unexpected or incomplete scheme page")
    dates = re.findall(r"List of stores as of (\d{1,2} [A-Za-z]+ \d{4})\s*<", page)
    if len(dates) != 1:
        raise ValueError("Missing or ambiguous store list date")
    as_of = datetime.strptime(dates[0], "%d %B %Y").date()
    if not 0 <= (today - as_of).days <= 365:
        raise ValueError(f"Store list is over one year old or future dated ({as_of})")
    tables = re.findall(r"<h3>([^<]+)</h3>\s*<table>(.*?)</table>", page, re.S)
    if (len(tables) != len(STATES) or len(tables) != page.count("<table")
            or {name for name, _ in tables} != set(STATES.values())):
        raise ValueError("Missing, additional or repeated state table")
    rows = []
    for name, table in tables:
        state = next(k for k, v in STATES.items() if v == name)
        header, = re.findall(r"<thead>(.*?)</thead>", table, re.S)
        if [text(h) for h in re.findall(r"<th>(.*?)</th>", header, re.S)] != ["Store Name", "Community", "Managed By"]:
            raise ValueError(f"Changed {state} table columns")
        body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
        entries = re.findall(r"<tr>(.*?)</tr>", body, re.S)
        if (not entries or table.count("<tr") != len(entries) + 1 or table.count("</tr>") != len(entries) + 1
                or table.count("<td") != len(entries) * 3):
            raise ValueError(f"Incomplete {state} store table")
        for entry in entries:
            cells = [text(c) for c in re.findall(r"<td>(.*?)</td>", entry, re.S)]
            if len(cells) != 3 or not all(cells):
                raise ValueError(f"Missing {state} store, community or manager")
            rows.append(dict(state=state, store=cells[0], community=cells[1], managed_by=cells[2]))
    if len({tuple(row.values()) for row in rows}) != len(rows):
        raise ValueError("Duplicate store row")
    return as_of.isoformat(), rows


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--state", type=str.upper, choices=list(STATES))
    parser.add_argument("--match", help="Substring of store, community or manager")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        query = (args.match or "").strip().casefold()
        if args.match is not None and not query:
            raise InvalidInput("Supply a store, community or operator")
        doc = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=12, max_bytes=2_000_000)
        stamp, rows = parse(doc, datetime.now(ZoneInfo("Australia/Sydney")).date())
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        selected = [r for r in rows if (not args.state or args.state == r["state"])
                    and any(query in r[k].casefold() for k in ("store", "community", "managed_by"))]
        meta.update(total=len(rows), returned=len(selected), paging_complete=True, warning=WARNING)
        if not selected:
            raise InvalidInput(f"No match in the {stamp} list. Current participation unknown.")
        return result_envelope(selected, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Sydney time zone required", meta)
    except nzfetch.Blocked as exc:
        return error_envelope(4, f"network error: blocked: {exc}", meta, retry_after=exc.retry_after)
    except nzfetch.FetchError as exc:
        return error_envelope(5, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify NIAA store tables: {exc}", meta)


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"NIAA as of {info['latest_data']} • {info['returned']} of {info['total']} stores • {WARNING}")
        for row in data["results"]:
            print(row["state"], row["community"], row["store"], row["managed_by"], sep=" | ")
        print(URL, "retrieved", info["retrieved_at"])
        print(LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
