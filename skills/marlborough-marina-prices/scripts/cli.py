#!/usr/bin/env python3
"""Read prices published by Picton, Waikawa and Havelock marinas."""
import argparse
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

OWNER = "Marlborough Marinas"
BASE = "https://marlboroughmarinas.co.nz/"
SITES = {"picton": "picton/", "havelock": "havelock-old/", "waikawa": "waikawa/"}
NOTICE = ("Undated listed prices only. Rate validity, GST treatment and availability unknown. "
          "POA means price on application. Blank rates are unlisted.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def price(value):
    if value == "POA":
        return value
    if not re.fullmatch(r"\$(?:\d+|\d{1,3}(?:,\d{3})+)\.\d{2}", value):
        raise ValueError(f"Unverified price {value[:40]}")
    return float(value[1:].replace(",", ""))


def read_table(heading, header, body):
    category = clean(heading)
    labels = [clean(c).lower() for c in re.findall(r"<th>(.*?)</th>", header)]
    if not category or header.count("<th") != len(labels):
        raise ValueError("Incomplete price header")
    if labels == ["", "per annum", "per month"]:
        periods = ["annual", "monthly"]
    elif labels == ["", "", "per annum"]:
        periods = ["annual_per_metre"]
    elif labels in (["berthage", "per day"], ["berthage", "per day", "per month"]):
        periods = ["daily", "monthly"][:len(labels)-1]
    else:
        raise ValueError(f"Unknown price periods for {category}")
    if ("daily" in periods) != (category == "Casual Charges"):
        raise ValueError("Mismatched daily price table")
    rows = re.findall(r"<tr>(.*?)</tr>", body)
    if len(rows) != body.count("<tr") or len(rows) != body.count("</tr>"):
        raise ValueError("Unrecognised price rows")
    notes, entries = [], []
    for row in rows:
        cells = [clean(c) for c in re.findall(r"<td>(.*?)</td>", row)]
        if len(cells) != len(labels) or len(cells) != row.count("<td") or len(cells) != row.count("</td>"):
            raise ValueError(f"Column mismatch for {category}")
        label, *values = cells
        if not any(cells):
            continue
        if not any(values) and re.fullmatch(r"\((?:Catamaran Berths|Electricity consumption charge) - .+\)", label):
            notes.append(label)
            continue
        if not label or not values[0]:
            raise ValueError("Missing label or amount")
        if periods == ["annual_per_metre"] and values.pop(0) != "per metre":
            raise ValueError("Missing per metre unit")
        prices = {k: price(v) if v else None for k, v in zip(periods, values)}
        if "daily" not in prices and None in prices.values():
            raise ValueError("Missing long-term rate")
        entries.append(dict(category=category, item=label, prices_nzd=prices))
    if not entries or len(entries) != len({e["item"] for e in entries}):
        raise ValueError(f"Empty or duplicate entries in {category}")
    for entry in entries:
        entry["table_notes"] = notes
    return entries


def parse(page, site):
    page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.S)
    page = " ".join(page.split())
    if (page.count("</html>") != 1 or f"<title>{site.title()} Marina - Marlborough Marinas</title>" not in page
            or re.search(r"[?&]page=\d", page, re.I)):
        raise ValueError("Wrong marina, truncated or paged data")
    empty_page.no_next_page(page)
    tables = re.findall(r'<div class="marina-table-header"> (.*?) </div> '
                        r'<div class="table-responsive-md"><table class="table"><thead><tr>(.*?)</tr></thead>'
                        r'<tbody>(.*?)</tbody></table>', page)
    if len(tables) != 6 or page.count("<table") != len(tables) or page.count('class="marina-table"') != len(tables):
        raise ValueError("Changed or missing price tables")
    groups = [read_table(*t) for t in tables]
    names = {g[0]["category"] for g in groups}
    if "Casual Charges" not in names or len(names) != len(groups):
        raise ValueError("Duplicate or missing price group")
    results = [r for group in groups for r in group]
    meta = provenance(BASE + SITES[site], OWNER)
    meta.update(marina=site, currency="NZD", effective_date=None, warning=NOTICE, tables=len(tables),
                timezone="Pacific/Auckland", total=len(results), returned=len(results), paging_complete=True)
    return result_envelope(results, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("marina", choices=SITES)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url += SITES[args.marina]
        page = nzfetch.fetch_text(url, allowed_hosts={"marlboroughmarinas.co.nz"}, timeout=12, max_bytes=500000, same_page=True)
        data = parse(page, args.marina)
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify prices: {exc}"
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
        print(meta["total"], "entries | NZD |", NOTICE)
        last = None
        for row in data["results"]:
            if row["category"] != last:
                last = row["category"]
                print(last, *row["table_notes"], sep=" | ")
            print(row["item"], *(f"{k.replace('_', ' ')}: {v if v is not None else 'unlisted'}"
                                 for k, v in row["prices_nzd"].items()), sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
