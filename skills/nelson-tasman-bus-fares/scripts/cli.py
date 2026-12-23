#!/usr/bin/env python3
"""Read Nelson Tasman eBus fares and transfer rules for routes 1 to 6."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://ebus.nz/using-ebus/fares-and-zones/"
OWNER = "eBus Nelson Tasman"
WARNING = ("Routes 1–6 only. Effective date and current validity unknown. "
           "Excludes the superseded Late Late Bus. No trip, eligibility or availability checks.")
# Expected category ranges for merged price cells, in source order.
LAYOUT = {
    "Bee Card": [
        ["Adult"],
        ["Infant under 5", "SuperGold Card - Off peak only"],
        ["Child 5 – 12", "Youth 13 – 18", "Tertiary Student with Student ID", "Community Services Card"],
    ],
    "Cash": [["Adult"], ["Infant under 5"], ["Child 5 – 18"], ["Concessions"]],
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def one(pattern, body):
    values = re.findall(pattern, body, re.S)
    if len(values) != 1 or not clean(values[0]):
        raise ValueError("Missing or repeated fare conditions")
    return clean(values[0])


def fares(table, payment, zone):
    header = re.findall(r"<th>(.*?)</th>", table, re.S)
    if [clean(h) for h in header] != [payment + " Fares", "1 Zone", "2 Zones", "3 Zones"]:
        raise ValueError("Unexpected eBus fare headings")
    blocks = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    groups = LAYOUT[payment]
    if (len(blocks) != 1 + sum(map(len, groups)) or len(blocks) != table.count("<tr")
            or "<td" in blocks[0]):
        raise ValueError("Incomplete or extra price rows")
    result = []
    for group in groups:
        span = f' rowspan="{len(group)}"' if len(group) > 1 else ""
        for pos, expected in enumerate(group):
            row = blocks[len(result)+1]
            cells = re.findall(r"<td([^>]*)>(.*?)</td>", row, re.S)
            if (len(cells) != (1 if pos else 4) or row.count("<td") != len(cells)
                    or cells[0][0] or clean(cells[0][1]) != expected):
                raise ValueError(f"Unexpected {payment} passenger row for {expected}")
            if pos == 0:
                amounts = [clean(body) for _, body in cells[1:]]
                if (any(attr != span for attr, _ in cells[1:])
                        or not all(re.fullmatch(r"Free|\$\d+\.\d{2}", v) for v in amounts)):
                    raise ValueError("Changed fare or merged price cell")
            result.append(dict(payment=payment, passenger=expected, zones=zone, fare=amounts[zone-1]))
    return result


def parse(page, zone):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ("</html>" not in page or "\ufffd" in page or page.count("<table") != 2
            or re.search(r'rel="next"|[?&]page=|load more', page, re.I)):
        raise ValueError("Incomplete or changed fare page")
    before, bee, between, cash, after = re.split(r"<table\b[^>]*>(.*?)</table>", page, flags=re.S)
    if not clean(before).endswith("Routes 1, 2, 3, 4, 5 and 6"):
        raise ValueError("Route coverage changed")
    rows = fares(bee, "Bee Card", zone) + fares(cash, "Cash", zone)
    teen = one(r"(If your teenager is paying cash,.*?)</p>", between)
    concession = one(r"<h4>Concessions</h4>\s*<p[^>]*>(.*?)</p>", after)
    transfers = one(r"<h4>Transfers</h4>(.*?)</div>", after)
    if "adult fare" not in teen or "Bee Card" not in concession or not all(
        term in transfers for term in ("Bee Card", "Cash", "transfer ticket", "tag", "hour")
    ):
        raise ValueError("Incomplete cash, concession or transfer rules")
    zones = re.findall(r"<h6>(.*?)</h6>\s*<p>(.*?)</p>", after, re.S)
    if len(zones) != 3 or after.count("<h6") != 3:
        raise ValueError("Changed fare zone descriptions")
    areas = []
    for number, (name, routes) in enumerate(zones, 1):
        if not clean(name).startswith(f"Zone {number} ") or not clean(routes).startswith("Route"):
            raise ValueError("Unexpected fare zone")
        areas.append(dict(zone=clean(name), routes=clean(routes)))
    meta = provenance(URL, OWNER)
    meta.update(total=len(rows), paging_complete=True, currency="NZD", timezone="Pacific/Auckland",
                effective_date=None, warning=WARNING, zone_count=zone, areas=areas,
                cash_age_note=teen, concessions=concession, transfers=transfers)
    return result_envelope(rows, meta)


def display(data):
    meta = data["meta"]
    print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
    print(f"{meta['zone_count']} zone(s) | NZD | Pacific/Auckland | {meta['total']} rows, full page")
    print(WARNING)
    for row in data["results"]:
        print(row["payment"], row["passenger"], row["fare"], sep=" | ")
    for area in meta["areas"]:
        print(area["zone"], area["routes"], sep=" | ")
    print(meta["cash_age_note"], meta["concessions"], meta["transfers"], sep="\n")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--zones", type=int, choices=range(1, 4), required=True, help="published zone count")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"ebus.nz"}, timeout=12, max_bytes=500_000)
        data = parse(page, args.zones)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        display(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
