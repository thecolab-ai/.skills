#!/usr/bin/env python3
"""Read Beachcomber Cruises' indicative NZD price list for Picton departures."""
import argparse
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.beachcombercruises.co.nz"
URL = ROOT + "/about/cruise-and-walk-prices"
OWNER = "Beachcomber Cruises"
RIGHTS = "Copyright Beachcomber Cruises. All rights reserved."
AGES = ["Adults 15+", "Children 5-14", "Infant 0-4"]
SECTIONS = {"Most Popular": ("Scenic Cruises", 10), "Package name": ("Queen Charlotte Track", 18)}
NOTE = ("Indicative starting prices only. Validity dates unknown. Final prices set at booking. "
        "N/A gives no price. Availability unconfirmed.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


class PriceList(HTMLParser):
    """Read the visible cells, ignoring Webflow's hidden alternative prices."""
    def __init__(self):
        super().__init__()
        self.records = []
        self.stack = []
        self.cells = []
        self.link = None
        self.header = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set(attrs.get("class", "").split())
        hidden = "w-condition-invisible" in classes
        if "pricing-table_row" in classes:
            if self.stack or tag != "div" or hidden:
                raise ValueError("Unexpected price row")
            self.header = "is-header" in classes
            self.cells = []
            self.link = None
        elif not self.stack:
            return
        elif tag not in ("div", "a"):
            raise ValueError("Unknown price markup")
        elif len(self.stack) == 1:
            if "pricing-table_cell" not in classes:
                raise ValueError("Changed price columns")
            if tag == "a":
                if self.cells or hidden or self.header:
                    raise ValueError("Unexpected product link")
                self.link = attrs.get("href")
            if not hidden:
                self.cells.append([])
        elif classes - {"w-condition-invisible", "w-dyn-bind-empty"}:
            raise ValueError("Unrecognised price formatting")
        self.stack.append((tag, hidden or bool(self.stack and self.stack[-1][1])))

    def handle_data(self, data):
        if self.stack and not self.stack[-1][1] and data.strip():
            if len(self.stack) < 2:
                raise ValueError("Unassigned price text")
            self.cells[-1].append(data.strip())

    def handle_endtag(self, tag):
        if not self.stack:
            return
        if self.stack.pop()[0] != tag:
            raise ValueError("Broken price row")
        if not self.stack:
            cells = [" ".join(parts) for parts in self.cells]
            if len(cells) != 4 or not all(cells):
                raise ValueError("Expected name and three visible prices")
            self.records.append((self.header, self.link, cells))


def parse(page):
    if (page.count("</html>") != 1 or "\ufffd" in page or "w-pagination-next" in page
            or re.search(r"""rel=['"]next['"]""", page, re.I) or "Pricing is indicative only" not in page
            or not re.search(r">From\s+NZD<", page)):
        raise ValueError("Incomplete, paged or changed pricing page")
    stamp, = re.findall(r"<!-- Last Published: (.*?) GMT\+0000 \(Coordinated Universal Time\) -->", page)
    published = datetime.strptime(stamp, "%a %b %d %Y %H:%M:%S").replace(tzinfo=timezone.utc)
    if published > datetime.now(timezone.utc):
        raise ValueError("Future website publication time")
    table = PriceList()
    table.feed(page)
    table.close()
    if table.stack:
        raise ValueError("Unfinished prices")
    rows = []
    counts = {}
    seen = set()
    for header, link, cells in table.records:
        name, *prices = cells
        if header:
            if name not in SECTIONS or prices != AGES or name in counts:
                raise ValueError("Unexpected price group or age bands")
            section = name
            counts[section] = 0
            continue
        if (not counts or not link or link in seen
                or not re.fullmatch(r"/marlborough-sounds/cruises-and-walks/[a-z0-9-]+", link)):
            raise ValueError("Unknown or duplicate product")
        if not all(re.fullmatch(r"\$ [1-9]\d*(?:\.\d{2})?|Free|N/A", price) for price in prices):
            raise ValueError("Invalid visible price")
        seen.add(link)
        counts[section] += 1
        rows.append(dict(group=SECTIONS[section][0], product=name, url=ROOT + link,
                         prices=dict(zip(AGES, prices))))
    if (list(counts) != list(SECTIONS) or any(counts[key] < minimum for key, (_, minimum) in SECTIONS.items())
            or len(rows) != page.count('class="pricing-table_item w-dyn-item"')
            or not any(p.startswith("$") for r in rows for p in r["prices"].values())):
        raise ValueError("Incomplete product list")
    return published.isoformat(), rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="part of a product or group name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = args.query.strip().casefold() if args.query is not None else ""
        if args.query is not None and not term:
            raise InputError("Supply part of a name")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.beachcombercruises.co.nz"},
                                  max_bytes=1_000_000, timeout=12)
        published, rows = parse(page)
        selected = [r for r in rows if term in r["product"].casefold() or term in r["group"].casefold()]
        if not selected:
            raise InputError("No matching published product. Price unknown.")
        meta = provenance(URL, OWNER, licence=RIGHTS, latest_data=published)
        meta.update(currency="NZD", total=len(rows), returned=len(selected), paging_complete=True,
                    date_basis="Website publication only", note=NOTE)
        result = result_envelope(selected, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        result = error_envelope(code, f"Price lookup failed: {exc}", provenance(URL, OWNER, licence=RIGHTS),
                                retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(URL, result["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | {len(selected)} of {len(rows)} | From NZD | {NOTE}")
        for row in selected:
            print(f"{row['group']} | {row['product']} | {row['url']}")
            print(" | ".join(f"{label} {price}" for label, price in row["prices"].items()))
        print(f"{URL} | Website published {published} | Retrieved {meta['retrieved_at']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
