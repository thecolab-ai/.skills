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


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def today():
    return datetime.now(NZ).date()


def category_key(value):
    term = plain(value).replace("non fiction", "nonfiction")
    for key, heading in CATEGORIES.items():
        if term == plain(key) or plain(value) == plain(heading):
            return key
    return value


def isbn_digits(value):
    return plain(value).replace(" ", "")


def week(page):
    headings = re.findall(r"<h1>Bestsellers for the week ending Sat (\d{1,2})(?:st|nd|rd|th)? "
                          r"([A-Za-z]+ \d{4})</h1>", page)
    if len(headings) != 1:
        raise ValueError("Missing or repeated week ending")
    end = datetime.strptime(" ".join(headings[0]), "%d %B %Y").date()
    age = (today() - end).days
    if end.weekday() != 5 or age < 0:
        raise ValueError(f"Future or non-Saturday chart ending {end}")
    return end, age


def hidden(attributes):
    return re.search(r"""\shidden(?=[\s=>/]|$)|\saria-hidden\s*=\s*['"]?true\b|"""
                     r"""\sclass\s*=\s*['"][^'"]*\bhidden\b|display\s*:\s*none|line-through""",
                     attributes, re.I)


def parse_table(table, category):
    entries = re.findall(r"<tr\b([^>]*)>(.*?)</tr>", table, re.S)
    if not 1 <= len(entries) <= 5 or table.count("<tr") != len(entries):
        raise ValueError(f"Expected five six-column rows in {category}")
    rows = []
    last_rank = 0
    printed_ranks = []
    for position, (attributes, entry) in enumerate(entries, 1):
        if hidden(attributes):
            continue
        values = []
        for cell in re.findall(r"<td\b[^>]*>.*?</td>", entry, re.S):
            if re.search(r"<(?:del|s|strike)\b", cell, re.I) or any(
                    hidden(tag) for tag in re.findall(r"<[^>]*>", cell)):
                values.append("")
            else:
                values.append(" ".join(html.unescape(re.sub(r"<[^>]+>", "", cell)).split()))
        # With a missing row, only explicit ranks can identify the remaining positions.
        if len(entries) < 5:
            if not values or not re.fullmatch("[1-5]", values[0]) or int(values[0]) <= last_rank:
                raise ValueError(f"Ambiguous ranks in {category}")
            position = last_rank = int(values[0])
        if values and re.fullmatch("[1-5]", values[0]):
            printed_ranks.append(int(values[0]))
        if len(values) != 6 or entry.count("<td") != 6 or values[0] != str(position):
            continue
        _, isbn, title, author, publisher, price = values
        isbn = isbn_digits(isbn)
        if not re.fullmatch(r"97[89]\d{10}", isbn):
            isbn = None
        amount = price[1:] if re.fullmatch(r"\$\d+\.\d\d", price) else None
        rows.append(dict(category=category, chart=CATEGORIES[category], rank=position,
                         isbn=isbn, title=title, author=author, publisher=publisher, price_nzd=amount))
    # Even a row in the expected position is ambiguous if another row claims its rank.
    rows = [r for r in rows if printed_ranks.count(r["rank"]) == 1]
    codes = [r["isbn"] for r in rows]
    for row in rows:
        if codes.count(row["isbn"]) > 1:
            row["isbn"] = None
    return rows


def parse(page, category, query):
    end, age = week(page)
    source, marker, _ = page.partition("Charts produced by NielsenIQ BookData NZ")
    if not marker or re.search(r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b|[?&]page=\d""", page, re.I):
        raise ValueError("Missing chart credit or unexpected pagination")
    parts = re.split(r"<h2>(.*?)</h2>", source)
    if parts[1::2] != list(CATEGORIES.values()) or source.count("<table") != len(CATEGORIES):
        raise ValueError("Changed or missing bestseller charts")
    records, skipped = [], []
    intact_chart = False
    uncertain = False
    for name, section in zip(CATEGORIES, parts[2::2]):
        tables = re.findall(r"<table\b[^>]*>(.*?)</table>", section, re.S)
        if len(tables) != 1:
            raise ValueError("Missing or extra table")
        chart = parse_table(tables[0], name)
        intact_chart |= len(chart) == 5
        chart = [r for r in chart if r["title"] or r["isbn"]]
        ranks = {r["rank"] for r in chart}
        skipped.extend(f"{name} #{i}" for i in range(1, 6) if i not in ranks)
        if len(ranks) < 5 and (not category or name == category):
            uncertain = True
        records.extend(chart)
    if not intact_chart:
        raise ValueError("Unexpected row layout across all charts")
    gaps, rows = [], []
    digits = isbn_digits(query)
    usable = False
    for row in records:
        label = f"{row['category']} #{row['rank']}"
        unknown = [key for key in ("isbn", "title", "author", "publisher") if not row[key]]
        if unknown:
            gaps.append(label + " " + ", ".join(unknown))
        if not category or row["category"] == category:
            usable = True
            if not row["title"] or not row["author"] or (digits.isdigit() and not row["isbn"]):
                uncertain = True
            if (query in plain(row["title"]) or query in plain(row["author"])
                    or digits in (row["isbn"] or "")):
                rows.append(row)
    notes = []
    if skipped:
        notes.append(f"Skipped entries ({len(skipped)}): " + ", ".join(skipped))
    if gaps:
        notes.append(f"Unknown fields ({len(gaps)} entries): " + " / ".join(gaps))
    if not usable:
        raise ValueError("No identifiable books in selection. " + " ".join(notes))
    if not rows and uncertain:
        raise ValueError("No verified match. " + " ".join(notes))
    if not rows:
        raise InputError(f"No matching top-five entry for the week ending {end}. Other ranks unknown. " + " ".join(notes))
    meta = provenance(SOURCE, OWNER, latest_data=end.isoformat())
    meta.update(week_ending=end.isoformat(), time_zone="Pacific/Auckland", age_days=age, currency="NZD",
                source_total=5 * len(CATEGORIES), returned=len(rows), paging_complete=True, notice=NOTICE,
                attribution="NielsenIQ BookData NZ via Booksellers NZ")
    if age >= 7:
        meta["warning"] = f"Chart ending {end} is {age} days old. A more recent chart may exist."
    missing = [f"{r['category']} #{r['rank']}" for r in records if r["price_nzd"] is None]
    meta.update(partial=bool(missing or notes), skipped=skipped, skipped_count=len(skipped), unknown_prices=len(missing))
    if missing:
        notes.append(f"Prices unknown ({len(missing)}): " + ", ".join(missing))
    if notes:
        warning = ". ".join(notes)
        meta["warning"] = (meta.get("warning", "") + " " + warning).strip()
    return result_envelope(rows, meta)


def lookup(args):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--category", choices=CATEGORIES, type=category_key)
    parser.add_argument("--query", help="substring of title, author or ISBN (spaces and hyphens optional)")
    parser.add_argument("--json", action="store_true")
    try:
        opts = parser.parse_args(args)
        query = plain(opts.query)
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
                  f"{row['publisher']} | {row['isbn'] or 'ISBN unknown'} | NZD {row['price_nzd'] or 'unknown'}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
