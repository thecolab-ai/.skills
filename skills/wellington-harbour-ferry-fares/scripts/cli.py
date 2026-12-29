#!/usr/bin/env python3
"""Read East by West Ferries passenger fare tables for Wellington Harbour."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "East by West Ferries"
BASE = "https://eastbywest.co.nz/ferry-services/"
ROUTES = {"days-bay": "queens-wharf-days-bay-trips/", "somes": "matiu-somes-island/"}
DAYS = ("Adult", "Tertiary Student", "Accessible Concession", "Community Connect Concession", "Child", "Infant")
ISLAND = ("Adult", "Supergold card holder", "Connect Concession", "Child", "Infant")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", s)).split())


def price(value):
    if value == "–":
        return None
    if not re.fullmatch(r"\$\d+(?:\.\d{2})?", value):
        raise ValueError(f"Unrecognised fare {value[:40]}")
    return float(value[1:])


def table_rows(raw):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", raw)
    if not rows or len(rows) != raw.count("<tr") or len(rows) != raw.count("</tr>") or "<th" in raw:
        raise ValueError("Incomplete price rows")
    grid = []
    for row in rows:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row)
        if (not cells or len(cells) != row.count("<td") or len(cells) != row.count("</td>")
                or "rowspan" in row or ("colspan" in row and row != rows[-1])):
            raise ValueError("Changed fare columns")
        grid.append([clean(c) for c in cells])
    return grid


def parse(page, route, today):
    # The publisher leaves this outer wrapper open at the end of the body.
    if "<div#PageContainer> not closed before </body> in <body>" in empty_page.read(page).faults:
        page = page.replace("</body>", "</div></body>", 1)
    empty_page.whole_list(page)
    island = route == "somes"
    page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.S)
    page = " ".join(page.split())
    if page.count("</html>") != 1 or re.search(r"[?&]page=\d", page, re.I):
        raise ValueError("Incomplete or paged fare information")
    marker = "<h3>Prices (including visitor fee)</h3>" if island else '<div id="tab-fares"'
    _, section = page.split(marker)
    raw, = re.findall(r"<table\b[^>]*>(.*?)</table>", section)
    if section.count("<table") != 1 or section.count("</table>") != 1:
        raise ValueError("Unexpected additional table")
    intro = section.split("<table")[0]
    header, *body, foot = table_rows(raw)
    notes, = foot
    columns = ["Return"] if island else ["1 way", "Return", "10 Trip"]
    categories = ISLAND if island else DAYS
    if header[1:] != columns or len(body) != len(categories):
        raise ValueError("Changed ticket types or fare categories")
    required = ("Under 5s", "1 carer", "Supergold", "visitor fee" if island else "10-trip")
    if not all(word in notes for word in required):
        raise ValueError("Missing fare conditions")
    if island:
        valid, = re.findall(r"^Mātiu/Somes Island \(valid from ([^)]+)\)$", header[0])
        fee, = re.findall(r"These prices include a (\$[\d.]+) Mātiu/Somes visitor fee", clean(intro))
        identity, = re.findall(r"<p>(Valid ID / credentials.*?)</p>", intro)
        notes = clean(identity) + " " + notes
    else:
        if header[0] != "Queens Wharf – Days Bay":
            raise ValueError("Wrong route")
        valid, = re.findall(r"<h3><strong>Queens Wharf &#8211; Days Bay Fares</strong></h3> "
                            r"<p><strong>Valid from ([^<]+)</strong></p>", intro)
    effective = datetime.strptime(valid, "%d %B %Y").date()
    if effective > today:
        raise ValueError("Fares are future dated")
    fares = []
    for (label, *values), expected in zip(body, categories):
        if not label.startswith(expected) or len(values) != len(columns):
            raise ValueError("Unexpected fare row")
        prices = dict(zip(columns, map(price, values)))
        if all(v is None for v in prices.values()):
            raise ValueError("No fares for this category")
        fares.append(dict(passenger=label, prices_nzd=prices))
    meta = provenance(BASE + ROUTES[route], OWNER, latest_data=effective.isoformat())
    meta.update(route=header[0].split(" (valid")[0], valid_from=effective.isoformat(),
                timezone="Pacific/Auckland", currency="NZD", conditions=notes,
                total=len(fares), returned=len(fares), paging_complete=True)
    if island:
        meta["included_visitor_fee_nzd"] = price(fee)
    return result_envelope(fares, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("route", choices=ROUTES)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url += ROUTES[args.route]
        page = nzfetch.fetch_text(url, allowed_hosts={"eastbywest.co.nz"}, timeout=12, max_bytes=700000, same_page=True)
        data = parse(page, args.route, nztime.now().date())
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify fares: {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(f"{OWNER} | {url} | retrieved {meta['retrieved_at']}")
        print(meta["route"], "| valid from", meta["valid_from"], "Pacific/Auckland |", meta["total"], "categories | NZD")
        if "included_visitor_fee_nzd" in meta:
            print("Prices include visitor fee. Published fee NZD", meta["included_visitor_fee_nzd"])
        for row in data["results"]:
            print(row["passenger"], *(f"{k}: {v:.2f}" if v is not None else f"{k}: unlisted"
                                      for k, v in row["prices_nzd"].items()), sep=" | ")
        print(meta["conditions"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
