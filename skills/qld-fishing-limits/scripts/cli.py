#!/usr/bin/env python3
"""Read Queensland recreational fishing tables for one water type."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

BASE = "https://www.qld.gov.au/recreation/activities/boating-fishing/rec-fishing/rules/limits-"
LICENCE = "© State of Queensland. CC BY 4.0 unless otherwise stated."
# Number of tables and body rows (including exception headings) at verification.
EXPECTED = {
    "tidal": {"Coral reef fin fish": (9, 48), "Other tidal fish": (28, 60), "Crabs": (1, 4),
              "Prawns, bugs and lobsters": (4, 8), "Molluscs and oysters": (5, 10),
              "Sharks and rays": (2, 15), "Sea cucumbers": (1, 4), "Worms and bait species": (2, 14)},
    "fresh": {"Freshwater fish": (15, 43), "Crustaceans": (4, 4)},
}
HEADERS = ["Species", "Size limit", "Possession limit"]
CAUTION = ("Published table matches only. Possession limits are not daily limits. Check current "
           "closures, protected species and local rules separately. No permission to fish is implied.")


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(fragment):
    text = re.sub(r"<(?:br\b[^>]*|/p|/li)>", " ", fragment)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def links(fragment):
    return list(dict.fromkeys(html.unescape(url) for url in re.findall(r'href="(https://[^"]+)"', fragment)))


def parse_table(table):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(rows) < 2 or len(rows) != table.count("<tr") or "</tbody>" not in table or "rowspan" in table:
        raise ValueError("Incomplete or changed species table")
    headers = [clean(cell) for cell in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)]
    if headers not in (HEADERS, HEADERS + ["Notes"]):
        raise ValueError("Unexpected fishing table headings")
    rules = []
    exception = False
    for row in rows[1:]:
        if "<th" in row:
            if exception or not rules or clean(row) not in ("Exception", "Exceptions"):
                raise ValueError("Unexpected exception heading")
            exception = True
            continue
        cells = [clean(cell) for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) != len(headers) or len(cells) != row.count("<td") or not all(cells):
            raise ValueError("Incomplete fishing rule")
        rules.append(dict(zip(("species", "size_limit", "possession_limit", "notes"), cells),
                          exception=exception))
    if not rules or rules[-1]["exception"] != exception:
        raise ValueError("Missing fishing rules or exceptions")
    return rules, len(rows) - 1


def section_tables(group, section):
    split = re.split(r"<h3\b[^>]*>(.*?)</h3>", section, flags=re.S)
    intro = split[0] if len(split) > 1 else ""
    subsections = list(zip(split[1::2], split[2::2])) if len(split) > 1 else [(group, section)]
    result, count = [], 0
    for title, block in subsections:
        table = re.split(r"<table\b[^>]*>|</table>", block)
        if len(table) != 3 or not clean(title):
            raise ValueError(f"Expected one table per heading in {group}")
        before, body, after = table
        rules, n = parse_table(body)
        count += n
        result.append({"group": group, "table": clean(title), "group_notes": clean(intro) or None,
                       "table_notes": clean(before + " " + after) or None, "rules": rules,
                       "links": links(intro + block)})
    return result, count


def today():
    return datetime.now(timezone(timedelta(hours=10))).date()


def parse(page, water):
    date_match = re.search(r"<dt>Last updated:</dt>\s*<dd>([^<]+)</dd>", page)
    title = re.search(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    if (not date_match or not title or 'rel="next"' in page
            or clean(title[1]) != f"Size and possession limits in {water} waters"):
        raise ValueError("Missing date, unexpected page or wrong water type")
    updated = datetime.strptime(date_match[1], "%d %B %Y").date()
    age = (today() - updated).days
    if age < 0 or age > 365:
        raise ValueError(f"Stale or future page date: {updated}")
    body = page[title.end():date_match.start()]
    sections = re.split(r"<h2\b[^>]*>(.*?)</h2>", body, flags=re.S)
    found, result = {}, []
    for heading, section in zip(sections[1::2], sections[2::2]):
        if "<table" not in section:
            continue
        group = clean(heading)
        if group in found:
            raise ValueError("Repeated rule group")
        tables, count = section_tables(group, section)
        found[group] = (len(tables), count)
        result.extend(tables)
    if (not result or found != EXPECTED[water] or body.count("<table") != len(result)
            or body.count("</table>") != len(result)):
        raise ValueError("Fishing table coverage changed or page incomplete")
    return updated.isoformat(), age, result


def lookup(water, species):
    query = species.strip().casefold()
    if not query:
        raise InvalidInput("Enter a species or table name")
    url = BASE + water
    page = nzfetch.fetch_text(url, allowed_hosts={"www.qld.gov.au"}, timeout=10, max_bytes=1_000_000)
    stamp, age, tables = parse(page, water)
    matches = [t for t in tables if query in t["table"].casefold()
               or any(query in r["species"].casefold() for r in t["rules"])]
    if not matches:
        raise InvalidInput("No listed species or table matched. Limits remain unknown.")
    meta = provenance(url, "State of Queensland", licence=LICENCE, latest_data=stamp)
    meta.update(waters=water, total_tables=len(tables), matching_tables=len(matches), paging_complete=True,
                warning=CAUTION, page_over_90_days_old=age > 90)
    return result_envelope(matches, meta)


def display(data):
    m = data["meta"]
    print(f"Queensland {m['waters']} waters | updated {m['latest_data']} | retrieved {m['retrieved_at']}")
    print(f"{m['source_url']} | {LICENCE}")
    print(f"Matching tables: {m['matching_tables']} of {m['total_tables']} on the full page")
    print(m["warning"])
    if m["page_over_90_days_old"]:
        print("Page last updated over 90 days ago. Current limits unknown.")
    for table in data["results"]:
        print(f"\n{table['group']} / {table['table']}")
        for key in ("group_notes", "table_notes"):
            if table[key]:
                print(table[key])
        for r in table["rules"]:
            prefix = "Exception: " if r["exception"] else ""
            print(f"{prefix}{r['species']} | {r['size_limit']} | {r['possession_limit']}")
            if r.get("notes"):
                print("  " + r["notes"])
        for url in table["links"]:
            print(url)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("waters", choices=EXPECTED)
    parser.add_argument("species", help="text in a species label or table heading")
    parser.add_argument("--json", action="store_true")
    url = BASE + "tidal"
    try:
        args = parser.parse_args(argv)
        url = BASE + args.waters
        data = lookup(args.waters, args.species)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        else:
            code = 2 if isinstance(exc, InvalidInput) else 6
        message = f"network error: {exc}" if code in (4, 5) else str(exc)
        if "--json" in argv:
            meta = provenance(url, "State of Queensland", licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=getattr(exc, "retry_after", None))))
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
