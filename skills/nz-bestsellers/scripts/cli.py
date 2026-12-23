#!/usr/bin/env python3
"""Read the weekly NZ BookScan top fives published by Booksellers NZ."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "Booksellers Aotearoa New Zealand"
SOURCE = "https://www.booksellers.co.nz/news/nielsen-bookscan"
CATEGORIES = {
    "nz-fiction": "NZ Fiction - Adults",
    "nz-nonfiction": "NZ Non-Fiction - Adults",
    "nz-children": "NZ Children and Teens",
    "international-fiction": "International Fiction - Adults (excluding NZ)",
    "international-nonfiction": "International Non-Fiction - Adults (excluding NZ)",
    "international-children": "International Children and Teens (excluding NZ)",
}
NOTICE = ("Top five per category from participating New Zealand booksellers. "
          "Prices are chart labels in NZD. Current prices, availability and units sold are unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def today():
    return datetime.now(NZ).date()


def normalise(value):
    return " ".join(unicodedata.normalize("NFD", value.casefold()).replace("\u0304", "").replace("’", "'").split())


def week(page):
    headings = re.findall(r"<h1>Bestsellers for the week ending Sat (\d{1,2})(?:st|nd|rd|th)? "
                          r"([A-Za-z]+ \d{4})</h1>", page)
    if len(headings) != 1:
        raise ValueError("Missing or repeated week ending")
    end = datetime.strptime(" ".join(headings[0]), "%d %B %Y").date()
    age = (today() - end).days
    if end.weekday() != 5 or not 0 <= age <= 28:
        raise ValueError(f"Stale, future or non-Saturday chart ending {end}")
    return end, age


def parse_table(table, category):
    entries = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if len(entries) != 5 or table.count("<tr") != 5 or table.count("<td") != 30:
        raise ValueError(f"Expected five six-column rows in {category}")
    rows = []
    for position, entry in enumerate(entries, 1):
        values = [" ".join(html.unescape(cell).split())
                  for cell in re.findall(r"<td\b[^>]*>([^<]*)</td>", entry)]
        if len(values) != 6 or not all(values):
            raise ValueError("Missing book field")
        rank, isbn, title, author, publisher, price = values
        if (rank != str(position) or not re.fullmatch(r"97[89]\d{10}", isbn)
                or not re.fullmatch(r"\$\d+\.\d\d", price)):
            raise ValueError("Unexpected rank, ISBN or price")
        rows.append(dict(category=category, chart=CATEGORIES[category], rank=position,
                         isbn=isbn, title=title, author=author, publisher=publisher, price_nzd=price[1:]))
    if len({r["isbn"] for r in rows}) != len(rows):
        raise ValueError("Repeated ISBN in one chart")
    return rows


def parse(page, category, query):
    end, age = week(page)
    source, marker, _ = page.partition("Charts produced by NielsenIQ BookData NZ")
    if not marker or re.search(r'rel="next"|[?&]page=\d', page):
        raise ValueError("Missing chart credit or unexpected pagination")
    parts = re.split(r"<h2>(.*?)</h2>", source)
    if parts[1::2] != list(CATEGORIES.values()) or source.count("<table") != len(CATEGORIES):
        raise ValueError("Changed or missing bestseller charts")
    records = []
    for name, section in zip(CATEGORIES, parts[2::2]):
        tables = re.findall(r"<table\b[^>]*>(.*?)</table>", section, re.S)
        if len(tables) != 1:
            raise ValueError("Missing or extra table")
        records.extend(parse_table(tables[0], name))
    rows = [r for r in records if (not category or r["category"] == category)
            and any(query in normalise(r[k]) for k in ("title", "author", "isbn"))]
    if not rows:
        raise InputError(f"No matching top-five entry for the week ending {end}. Other ranks unknown.")
    meta = provenance(SOURCE, OWNER, latest_data=end.isoformat())
    meta.update(week_ending=end.isoformat(), time_zone="Pacific/Auckland", age_days=age, currency="NZD",
                source_total=len(records), returned=len(rows), paging_complete=True, notice=NOTICE,
                attribution="NielsenIQ BookData NZ via Booksellers NZ")
    if age >= 7:
        meta["warning"] = f"Another full week has elapsed since {end}. A more recent chart may exist."
    return result_envelope(rows, meta)


def lookup(args):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--category", choices=CATEGORIES)
    parser.add_argument("--query", help="substring of title, author or ISBN without hyphens")
    parser.add_argument("--json", action="store_true")
    try:
        opts = parser.parse_args(args)
        query = normalise(opts.query or "")
        if opts.query is not None and not query:
            raise InputError("Supply a title, author or ISBN")
        data, _, final = nzfetch.fetch_bytes(SOURCE, timeout=16, max_bytes=1_000_000,
                                              allowed_hosts={"www.booksellers.co.nz"}, expect_json=False)
        if final != SOURCE:
            raise ValueError("Bestseller page moved")
        return parse(data.decode("utf-8"), opts.category, query)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(SOURCE, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(SOURCE, OWNER), retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Invalid weekly chart: {exc}", provenance(SOURCE, OWNER))


def main(args):
    data = lookup(args)
    meta = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{meta['attribution']} | {SOURCE} | retrieved {meta['retrieved_at']}")
        print(f"Week ending {meta['week_ending']} Pacific/Auckland | "
              f"{meta['returned']} of {meta['source_total']} entries on one page")
        print(meta["notice"])
        if "warning" in meta:
            print(meta["warning"])
        for row in data["results"]:
            print(f"{row['chart']} #{row['rank']} | {row['title']} | {row['author']} | "
                  f"{row['publisher']} | {row['isbn']} | NZD {row['price_nzd']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
