#!/usr/bin/env python3
"""Read the NSW Government's published Sydney road toll tables."""
import argparse
import html
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "State of New South Wales"
URL = "https://www.nsw.gov.au/driving-boating-and-transport/driving-nsw/tolling/toll-costs-by-road"
CREDIT = "© State of New South Wales. For current information go to www.nsw.gov.au."
TITLE = '<div class="nsw-accordion__title is-excluded">'
GST = "All toll charges include the Goods and Services Tax (GST)."
HARBOUR = "All vehicles using the Sydney Harbour Bridge and Tunnel pay the same amount."
SCOPE = ("Published table only. Effective dates unknown. Prices may be outdated. "
         "AUD including GST. Sydney local times (AEST or AEDT). No trip totals.")
# Number of price components per class, or special table layout.
LAYOUTS = {
    "Hills M2 Motorway": "points", "M5 South-West Motorway": 1, "Westlink M7 Motorway": 2,
    "Eastern Distributor": 1, "Sydney Harbour Tunnel and Sydney Harbour Bridge": "times",
    "Cross City Tunnel": 2, "Lane Cove Tunnel": 2, "WestConnex – M4": 3,
    "WestConnex - M4-M8 Link": 3, "WestConnex – M8": 3, "Westconnex – M5 East": 3,
    "WestConnex - Extended Trip/Multiple Stages": 3, "NorthConnex": 1,
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def table(block):
    cells = []
    for row in re.findall(r"<tr>(.*?)</tr>", block, re.S):
        pair = [clean(c) for c in re.findall(r"<t[dh]>(.*?)</t[dh]>", row, re.S)]
        if len(pair) != 2 or not all(pair):
            raise ValueError("incomplete toll row")
        cells.append(pair)
    if len(cells) < 2 or len(cells) != block.count("<tr"):
        raise ValueError("incomplete toll table")
    return cells[0], cells[1:]


def rates(block, header, size, components):
    labels, rows = table(block)
    if labels != [header, "Cost"] or len(rows) != size or len({k for k, _ in rows}) != size:
        raise ValueError("unexpected price table layout")
    for _, price in rows:
        if price.count("$") != components or len(re.findall(r"\$[0-9]+\.[0-9]{2,4}\b", price)) != components:
            raise ValueError("incomplete toll price")
    return dict(rows)


def road(name, block):
    layout = LAYOUTS[name]
    tables = re.findall(r"<table[^>]*>(.*?)</table>", block, re.S)
    if len(tables) != block.count("<table"):
        raise ValueError("truncated table")
    result = {"road": name}
    if layout == "times":
        times, = tables
        if HARBOUR not in block:
            raise ValueError("missing harbour vehicle scope")
        result["vehicles"] = HARBOUR
        result["by_time"] = rates(times, "Time", 6, 1)
        return result
    if not tables:
        raise ValueError("missing dimensions")
    labels, dimensions = table(tables[0])
    if labels != ["Class A dimensions", "Class B dimensions"] or len(dimensions) != 1:
        raise ValueError("invalid class table")
    result["dimensions"] = dict(zip(("Class A", "Class B"), dimensions[0]))
    if layout == "points":
        _, a, b = tables
        if re.findall("<h5>(.*?)</h5>", block, re.S) != ["Class A", "Class B"]:
            raise ValueError("unexpected toll point classes")
        first = rates(a, "Tollpoint", 6, 1)
        second = rates(b, "Toll point", 6, 1)
        if set(first) != set(second):
            raise ValueError("toll points differ across classes")
        result["by_class"] = {"Class A": first, "Class B": second}
    else:
        _, costs = tables
        prices = rates(costs, "Vehicle type", 2, layout)
        if set(prices) != set(result["dimensions"]):
            raise ValueError("unexpected vehicle classes")
        result["by_class"] = prices
        if any("cents/" in value and "$" in value for value in prices.values()):
            result["warning"] = "Source mixes dollar signs and cents per kilometre. Unit unclear. Quote as written."
        elif name == "WestConnex - M4-M8 Link":
            result["warning"] = "Source leaves the final amount in each cell unlabelled."
    return result


def parse(doc, query, meta):
    if ("</html>" not in doc or GST not in doc or "\ufffd" in doc or 'rel="next"' in doc
            or doc.count("<table") != 26):
        raise ValueError("incomplete or changed toll page")
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', doc)
    updated = date.fromisoformat(stamp)
    age = (datetime.now(ZoneInfo("Australia/Sydney")).date() - updated).days
    if age < 0:
        raise ValueError("future modification date")
    all_roads = {}
    for section in doc.split(TITLE)[1:]:
        title, block = section.split("</div>", 1)
        name = clean(title)
        if name in all_roads or name not in LAYOUTS:
            raise ValueError("unexpected or repeated toll section")
        all_roads[name] = road(name, block)
    if set(all_roads) != set(LAYOUTS):
        raise ValueError("missing toll section")
    rows = [r for name, r in all_roads.items() if query.casefold() in name.casefold()]
    if not rows:
        raise InputError("No matching toll road on this page. Omit --road to list all.")
    meta.update(latest_data=stamp, date_basis="page modified", effective_date=None, attribution=CREDIT,
                scope=("Page over 90 days old. " if age > 90 else "") + SCOPE,
                source_sections=len(all_roads), total_matches=len(rows), returned=len(rows), paging_complete=True)
    return result_envelope(rows, meta)


def display(result):
    m = result["meta"]
    print(f"{CREDIT} · {URL}")
    print(f"Page modified {m['latest_data']} · retrieved {m['retrieved_at']} · {m['scope']}")
    print(f"All {m['returned']} matching sections from {m['source_sections']}.")
    for r in result["results"]:
        print(r["road"])
        if "warning" in r:
            print(" ", r["warning"])
        if "by_time" in r:
            print(" ", r["vehicles"])
            for label, amount in r["by_time"].items():
                print(" ", label, amount)
        else:
            for label, price in r["by_class"].items():
                print(" ", label, "·", r["dimensions"][label])
                if isinstance(price, dict):
                    for point, amount in price.items():
                        print("   ", point, amount)
                else:
                    print("   ", price)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--road", help="substring of the toll road heading")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0 with exceptions")
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.road is not None and not args.road.strip():
            raise InputError("supply a nonblank road name")
        doc = nzfetch.fetch_text(URL, allowed_hosts={"www.nsw.gov.au"}, timeout=12, max_bytes=1_000_000)
        meta = provenance(URL, OWNER, licence="CC BY 4.0 with exceptions")
        result = parse(doc, (args.road or "").strip(), meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        message, retry = f"NSW toll page request failed: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        code, message = 6, f"invalid NSW toll page: {exc}"
    else:
        if "--json" in argv:
            print(json.dumps(result, ensure_ascii=False))
        else:
            display(result)
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
