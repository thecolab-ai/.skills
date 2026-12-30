#!/usr/bin/env python3
"""Read Inland Revenue's home office rates for business use."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://www.ird.govt.nz/income-tax/income-tax-for-businesses-and-organisations/types-of-business-expenses/using-your-home-for-your-business"
PUBLISHER = "Inland Revenue"
LICENCE = "© Crown copyright, Inland Revenue, CC BY 4.0 with exceptions"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def normalise(text):
    """Fold typography for comparisons, keeping separators and signs."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[‘’‛ʻʼ'\"“”]", "", text)
    return " ".join(re.sub("[‐‑‒–—―−]", "-", text).casefold().split())


def year_ending(value, *, single=False):
    value = re.sub("[‐‑‒–—―−]", "-", value.strip().strip("‘’“”"))
    if single and re.fullmatch(r"[0-9]{4}", value):
        return int(value)
    pair = re.fullmatch(r"([0-9]{4})\s*[-/]\s*([0-9]{4}|[0-9]{2})", value)
    if pair:
        year = int(pair[1]) + 1
        if 1000 <= year <= 9999 and str(year)[-len(pair[2]):] == pair[2]:
            return year
    return None


def household_notes(page):
    sections = re.findall(r"<h2>([^<]*)</h2>(.*?)(?=<h2>)", page, re.S)
    groups = [body for title, body in sections if normalise(plain(title)) == "splitting your household expenses"]
    if len(groups) != 1:
        raise ValueError("Missing or repeated household expense section")
    items = [plain(p) for p in re.findall(r"<p>(.*?)</p>", groups[0], re.S)]
    notes = []
    for phrase in ("registered for gst", "mortgage interest", "invoices and other records"):
        matches = [p for p in items if phrase in normalise(p)]
        if len(matches) != 1:
            raise ValueError("Changed household expense notes")
        notes.append(matches[0])
    return notes


def has_paging(page):
    # A rel attribute may contain several space-separated link types.
    values = re.findall(r"""\brel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I)
    return any({"prev", "next"}.intersection(html.unescape(v.strip("'\"")).lower().split()) for v in values)


def parse(page, today):
    if "</html>" not in page or has_paging(page):
        raise ValueError("Incomplete or paginated IRD page")
    dates = re.findall(r'<span class="ir-latest-date-value">([^<]+)</span>', page)
    if len(dates) != 1:
        raise ValueError("Missing or repeated IRD update date")
    updated = datetime.strptime(dates[0], "%d %b %Y").date()
    if updated > today:
        raise ValueError("Future IRD update date")

    sections = re.findall(r"<h2>([^<]*)</h2>((?:(?!<h2>).)*?)<h3>([^<]*)</h3>.*?<table>(.*?)</table>", page, re.S)
    if len(sections) != 1 or page.count("<table") != 1:
        raise ValueError("Missing or repeated home office schedule")
    title, intro, subtitle, table = sections[0]
    if (normalise(plain(title)) != "square metre rate option"
            or normalise(plain(subtitle)) != "square metre rates for each tax year"):
        raise ValueError("Changed home office schedule headings")
    paragraphs = [plain(p) for p in re.findall(r"<p>(.*?)</p>", intro, re.S)]
    notes = []
    for phrase in ("average cost of utilities", "does not include premises costs", "other expenses or depreciation"):
        matches = [p for p in paragraphs if phrase in normalise(p)]
        if len(matches) != 1:
            raise ValueError("Changed home office cost conditions")
        notes.append(matches[0].split("The equation")[0].strip())

    headings = [normalise(plain(c)) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    # IRD appends an empty layout row after the oldest rate.
    table = re.sub(r"<tr>\s*</tr>\s*(?=</tbody>)", "", table)
    blocks = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if (headings != ["tax year", "square metre rates"] or len(blocks) < 7
            or len(blocks) != table.count("<tr") or len(blocks) != table.count("</tr>")
            or table.count("<tbody>") != 1 or table.count("</tbody>") != 1
            or table.count("<td") != table.count("</td>")
            or table.count("<td") != sum(block.count("<td") for block in blocks[1:])):
        raise ValueError("Incomplete home office rates table or changed columns")
    rows, skipped = [], []
    latest_year = latest_label = None
    for index, block in enumerate(blocks[1:]):
        cells = [plain(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.S)]
        label = cells[0] if cells else ""
        year = year_ending(label)
        if year is None:
            skipped.append(label or f"row {index + 1}")
            continue
        # Keep the positions of malformed rows when checking for missing years.
        if latest_year is None:
            latest_year = year + index
        if year != latest_year - index:
            raise ValueError("Missing or duplicated tax year")
        if index == 0:
            latest_label = label
        value = cells[1] if len(cells) == 2 else ""
        rate = re.fullmatch(r"\$([1-9][0-9]*\.[0-9]{2}) per square metre", value)
        if not rate:
            skipped.append(label)
            continue
        rows.append(dict(tax_year=label, year_ending=year, nzd_per_square_metre=rate[1]))
    if not rows or latest_year < 2026 or latest_year - (len(blocks) - 2) > 2021:
        raise ValueError("Incomplete or unreadable IRD history")
    latest = date(latest_year, 3, 31)
    if latest > updated:
        raise ValueError("Inconsistent update date")
    return updated.isoformat(), notes, rows, latest, latest_label, skipped


def lookup(argv, today=None):
    today = today or datetime.now(NZ).date()
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", help="March ending year or tax year (2025, 2024-2025 or 2024/25), default all listed")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        year = year_ending(args.year, single=True) if args.year is not None else None
        if args.year is not None and year is None:
            raise Invalid("Supply the March ending year or consecutive tax years, e.g. 2025 or 2024/25")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.ird.govt.nz"}, timeout=10, max_bytes=500_000)
        if final.partition("#")[0].removesuffix("/") != URL:
            raise ValueError("Redirect changed the source page")
        page = body.decode("utf-8")
        updated, notes, rows, year_end, latest_label, skipped = parse(page, today)
        household = household_notes(page)
        total = len(rows) + len(skipped)
        results = [r for r in rows if year is None or r["year_ending"] == year]
        if not results:
            # A damaged price does not make the printed year range unknown.
            oldest = year_end.year - total + 1
            if skipped and (oldest <= year <= year_end.year or any(year_ending(s) is None for s in skipped)):
                raise ValueError(f"Cannot verify {year}. Skipped {len(skipped)} rows: {', '.join(skipped)}")
            raise Invalid(f"No published rate for that year. Listed years end {oldest}–{year_end.year}.")
        meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=updated)
        meta.update(total=total, returned=len(results), paging_complete=True,
                    skipped=len(skipped), skipped_rows=skipped, household_notes=household,
                    conditions=notes, timezone="Pacific/Auckland", latest_tax_year=latest_label)
        if (today - year_end).days > 480:
            meta["warning"] = "Latest listed year ended over 480 days ago."
        return result_envelope(results, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        else:
            code = 6
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        return error_envelope(code, message, provenance(URL, PUBLISHER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"Inland Revenue | {meta['returned']} of {meta['total']} tax years | NZD per square metre")
        if meta.get("warning"):
            print(meta["warning"])
        if meta["skipped"]:
            print(f"Skipped {meta['skipped']} rows: {', '.join(meta['skipped_rows'])}")
        for r in data["results"]:
            print(f"{r['tax_year']}  ${r['nzd_per_square_metre']}")
        for note in meta["conditions"]:
            print("-", note)
        print("General household expense notes from IRD")
        for note in meta["household_notes"]:
            print("-", note)
        print(f"{meta['source_url']} | Updated {meta['latest_data']} | Retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
