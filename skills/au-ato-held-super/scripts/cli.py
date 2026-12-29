#!/usr/bin/env python3
"""Read Australian Taxation Office tables 3a/3b or 3c/3e for a June year end."""
import argparse
from datetime import datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.ato.gov.au"
BASE = (f"https://{HOST}/about-ato/research-and-statistics/in-detail/super-statistics/"
        "super-accounts-data/super-data-lost-unclaimed-multiple-accounts-and-consolidations/")
URL = BASE + "ato-held-super-usm-and-sha"
OVERVIEW = BASE + "total-lost-fund-held-and-ato-held-super"
OWNER = "Australian Taxation Office"
LICENCE = "© Australian Taxation Office for the Commonwealth of Australia. No implied endorsement."
NOTE = ("ATO-held accounts, including matched and unmatched. Counts rounded to thousands, "
        "values to AUD millions. Totals are as printed and may differ from sums.")
AGE = "USM: member eligible age – 65 years and over"
CATEGORIES = ("USM: general, small and insoluble", AGE, "USM: deceased", "USM: inactive low balance accounts",
              "USM: former temporary resident", "USM: trustee voluntary payments", "USM: eligible rollover funds",
              "SHA: active", "SHA: inactive – consolidated revenue", "Total")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class PageLinks(HTMLParser):
    """Check link relations regardless of quoting, token order or whitespace."""

    def handle_starttag(self, tag, attrs):
        if tag not in ("link", "a", "area"):
            return
        attributes = dict(attrs)
        relations = (attributes.get("rel") or "").lower().split()
        if "next" in relations:
            raise ValueError("Unexpected pagination")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", cell)).split())


UNSAFE = re.compile(r"""rowspan|colspan|line-through|<(?:s|strike|del|script|style|template)\b|\shidden\b"""
                    r"""|\sclass\s*=\s*["']?(?:hidden|d-none)\b"""
                    r"""|aria-hidden\s*=\s*["']?true|display\s*:\s*none|visibility\s*:\s*hidden""", re.I)
MATCHING = {"Matched USM": "Table 3c: Matched USM accounts and values",
            "Unmatched USM": "Table 3e: Unmatched USM accounts and value"}


def table_rows(table):
    pattern = re.compile(r"<tr\b[^>]*>.*?</tr>", re.S)
    rows = pattern.findall(table)
    if (len(rows) < 2 or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>")
            or UNSAFE.search(pattern.sub("", table)) or UNSAFE.search(rows[0])):
        raise ValueError("ambiguous or incomplete table")
    headers = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)]
    if not headers or "<td" in rows[0]:
        raise ValueError("missing column labels")
    return headers, rows[1:]


def figure(value, amounts):
    pattern = (r"\$" if amounts else "") + r"(?:0|[1-9]\d{0,2}(?:,\d{3})*)"
    if re.fullmatch(pattern, value):
        return int(value.lstrip("$").replace(",", ""))
    return None


def read(table, amounts, years, year):
    headers, rows = table_rows(table)
    unit = "($m)" if amounts else "(000)"
    if headers != ["Category"] + [f"{y} {unit}" for y in years]:
        raise ValueError("changed year or unit")
    names = {plain(k): k for k in CATEGORIES}
    if amounts:
        names[plain("USM: member eligible age - age 65 and over")] = AGE
    result, unknown = {}, []
    for pos, row in enumerate(rows, 1):
        labels = re.findall(r"<th\b[^>]*>(.*?)</th>", row, re.S)
        label = clean(labels[0]) if labels else ""
        key = names.get(plain(label))
        if not key:
            unknown.append(f"Table 3{'b' if amounts else 'a'} row {pos}: {label[:80] or 'unknown category'}")
            continue
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        if (key in result or len(labels) != 1 or UNSAFE.search(row) or len(cells) != len(years)
                or row.count("<td") != len(years) or row.count("</td>") != len(years)):
            result[key] = None
            continue
        number = figure(clean(cells[years.index(year)]), amounts)
        result[key] = (label, number) if number is not None else None
    return result, unknown


def matching_row(table, year, category):
    headers, rows = table_rows(table)
    if headers != ["Financial year", "Accounts (000)", "Value ($m)"]:
        raise ValueError("changed matching table units")
    matches = []
    for row in rows:
        cells = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if cells and cells[0] == str(year):
            matches.append((row, cells))
    if len(matches) != 1:
        return None
    raw, cells = matches[0]
    if (len(cells) != 3 or UNSAFE.search(raw) or re.search(r"</?th\b", raw, re.I)
            or raw.count("<td") != 3 or raw.count("</td>") != 3):
        return None
    count, value = figure(cells[1], False), figure(cells[2], True)
    if count is not None and value is not None:
        return dict(category=category, value_category=category, accounts_thousands=count, value_aud_millions=value)
    return None


def parse(page, today, requested, matching):
    page = visible_html(page)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    links = PageLinks()
    links.feed(page)
    links.close()
    if "</html>" not in page:
        raise ValueError("incomplete or paginated page")
    stamp, = re.findall(r"<strong>Last updated </strong>(\d{1,2} \w+ 20\d\d)", page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    if updated.month < 7 or updated > today:
        raise ValueError("inconsistent page date")
    selected = {}
    for table in re.findall(r"<table\b[^>]*>.*?</table>", page, re.S):
        captions = re.findall(r"<caption>(.*?)</caption>", table, re.S)
        if len(captions) != 1:
            continue
        name = clean(captions[0])
        if name in selected:
            raise ValueError("duplicate table")
        selected[name] = table
    years = list(range(updated.year - 3, updated.year + 1))
    year = requested or years[-1]
    if year not in years:
        raise Invalid(f"Available June years are {years[0]} to {years[-1]}")
    rows, skipped = [], []
    if matching:
        for category, caption in MATCHING.items():
            row = matching_row(selected[caption], year, category)
            if row:
                rows.append(row)
            else:
                skipped.append(category)
    else:
        counts, extra_a = read(selected["Table 3a: Total USM: account numbers"], False, years, year)
        values, extra_b = read(selected["Table 3b: Total USM: account values"], True, years, year)
        skipped.extend(extra_a + extra_b)
        for key in CATEGORIES:
            if not counts.get(key) or not values.get(key):
                skipped.append(key)
                continue
            rows.append(dict(category=counts[key][0], value_category=values[key][0],
                             accounts_thousands=counts[key][1], value_aud_millions=values[key][1]))
    if not rows:
        raise ValueError("No verifiable ATO rows")
    return updated.isoformat(), year, rows, skipped


def year_end(value):
    value = value.strip().lower()
    if value == "latest":
        return None
    value = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in value)
    if re.fullmatch(r"20[0-9]{2}", value):
        return int(value)
    span = re.fullmatch(r"(20[0-9]{2})\s*[-\u2010-\u2015\u2212/]\s*((?:20)?[0-9]{2})", value)
    if span and str(int(span[1]) + 1).endswith(span[2]):
        return int(span[1]) + 1
    raise Invalid("Use the June year end, e.g. 2026, 2025-26 or latest")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", help="June year end, financial year range or latest")
    parser.add_argument("--matching", action="store_true", help="Matched and unmatched USM in tables 3c and 3e")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, OWNER, licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        requested = year_end(args.year)
        zone = ZoneInfo("Australia/Sydney")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=18, max_bytes=2_000_000)
        if final.rstrip("/") != URL.rstrip("/"):
            raise ValueError("Redirected to a different page")
        page = raw.decode("utf-8", "replace")
        today = datetime.now(zone).date()
        stamp, year, rows, skipped = parse(page, today, requested, args.matching)
        info = meta()
        tables = ["3c", "3e"] if args.matching else ["3a", "3b"]
        note = ("USM only. Counts rounded to thousands, values to AUD millions. "
                "These tables exclude SHA." if args.matching else NOTE)
        info.update(latest_data=stamp, financial_year_end=f"{year}-06-30", tables=tables, note=note,
                    total=len(rows) + len(skipped), returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if year == 2024 and not args.matching:
            info["warning"] = ("At verification, 2024 table 3a showed 6,778 thousand accounts, while overview table 1a showed 6,776 thousand. "
                               "Use the table reference and report the discrepancy. " + OVERVIEW)
        if (today - datetime.strptime(stamp, "%Y-%m-%d").date()).days > 455:
            info["warning"] = "Stale annual series. " + info.get("warning", "")
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone data. Install tzdata.", meta())
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, f"Unexpected response: {exc}", meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"Network error: {exc}. Try an Australian connection.", meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify ATO tables: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{licence} | {source_url} | updated {latest_data} | retrieved {retrieved_at}".format(**info))
        print("Tables", " and ".join(info["tables"]), "|", info["financial_year_end"],
              "|", info["returned"], "of", info["total"], "rows")
        print(info["note"])
        if info["partial"]:
            print("Partial. Skipped", info["skipped_count"], *info["skipped"], sep=" | ")
        if info.get("warning"):
            print(info["warning"])
        for row in data["results"]:
            print("{category} | {accounts_thousands:,} thousand accounts | AUD {value_aud_millions:,} million".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
