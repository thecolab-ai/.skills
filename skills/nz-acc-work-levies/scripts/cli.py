#!/usr/bin/env python3
"""Look up New Zealand ACC Work Account rates by classification unit."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://www.legislation.govt.nz/secondary-legislation/pco-drafted/2025/17/en/latest/"
PUBLISHER = "Parliamentary Counsel Office"
LICENCE = "No copyright in New Zealand legislation. Other site content Crown copyright CC BY."
NOTICE = ("ACC Work Account base rate in NZD per NZD 100 of earnings, excluding GST. "
          "Adjustments can apply. No classification decision or invoice calculation.")
YEARS = ("2025", "2026", "2027")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def cell_text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def tax_start(value):
    # Accept both the starting year and a consecutive April–March label.
    label = re.fullmatch(r"([0-9]{4})(?:\s*[/\-\u2010-\u2015\u2212]\s*([0-9]{2,4}))?", value.strip())
    for year in YEARS:
        end = str(int(year) + 1)
        if label and label[1] == year and label[2] in (None, end, end[2:]):
            return year
    raise Invalid("Use a covered tax year, e.g. 2026 or 2026/27.")


def industry_match(term, name):
    name = " ".join(plain(name).replace("&", " and ").split())
    if "&" not in term:
        return term in name
    # Keep word boundaries at an ampersand, even at either end of a search.
    return " and ".join(part.strip() for part in term.split("&")) in f" {name} "


def schedule(section, number, year):
    tax_year = f"{year}/{str(int(year) + 1)[2:]}"
    title = f"Schedule {number} Classifications and Work Account levy rates for {tax_year} tax year"
    if number == 3:
        title += " and any later tax year"
    heading, rest = section.split("</h2>", 1)
    if cell_text(heading) != title or rest.count("<table ") != 1:
        raise ValueError(f"Check Schedule {number} identity")
    body, _ = rest.split("</table>")
    blocks = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
    header = "Classification unit number Classification unit Levy rate per $100 of earnings ($)"
    unsafe = r"<(?:del|s|strike|template)\b|<[^>]*\shidden\b|line-through|display\s*:\s*none"
    if (len(blocks) < 2 or cell_text(blocks[0]) != header or len(blocks) != body.count("<tr")
            or len(blocks) != body.count("</tr>")
            or re.search(unsafe, re.sub(r"<tr\b[^>]*>.*?</tr>", "", body, flags=re.S) + blocks[0], re.I)):
        raise ValueError(f"Check Schedule {number} columns")
    rates = []
    for block in blocks[1:]:
        cells = re.findall(r'<td headers="[^"]+_(\w+)"[^>]*>(.*?)</td>', block, re.S)
        if (len(cells) != 5 or block.count("<td") != 5 or block.count("</td>") != 5
                or re.search(unsafe, block, re.I) or [key for key, _ in cells[::2]] != ["col1", "col2", "col3"]
                or not all(key.startswith("COLSPEC") for key, _ in cells[1::2])):
            rates.append(None)
            continue
        code, blank, industry, spacer, rate = [cell_text(cell) for _, cell in cells]
        if blank or spacer or not industry or not re.fullmatch(r"[0-9]{5}", code):
            rates.append(None)
            continue
        if not re.fullmatch(r"[0-9]+\.[0-9]{2}", rate):
            rate = None
        rates.append(dict(code=code, classification=industry, nzd_per_100=rate,
                          schedule=number, tax_year=tax_year))
    return rates


def parse(page, today, year):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if (page.count("</html>") != 1 or "<!--" in page
            or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\b)?next\b""", page, re.I)):
        raise ValueError("Incomplete or paginated legislation")
    sections = page.split('<h2 class="schedule">')
    intro = cell_text(sections[0])
    stamp, = set(re.findall(r"In force Latest version as at (\d\d? [A-Za-z]+ \d{4}) \| SL 2025/17", intro))
    version = datetime.strptime(stamp, "%d %B %Y").date()
    if (version > today or len(sections) != 7
            or "Accident Compensation (Work Account Levies) Regulations 2025" not in intro
            or "24 Levy exclusive of GST" not in intro
            or "is exclusive of goods and services tax payable on that levy" not in intro):
        raise ValueError("Check version, regulations or GST basis")
    tables = [schedule(sections[i], i, y) for i, y in enumerate(YEARS, 1)]
    selected = YEARS.index(year)
    rows, skipped = [], []
    seen = set()
    # Align complete, unique code lists in the requested year's source order.
    # If a code is damaged, compare by position and require agreement there.
    indexes = [{r["code"]: r for r in table if r} for table in tables]
    if (all(len(index) == len(table) for index, table in zip(indexes, tables))
            and indexes[0].keys() == indexes[1].keys() == indexes[2].keys()):
        tables = [[index[code] for code in indexes[selected]] for index in indexes]
    for index, peers in enumerate(zip(*tables, strict=True), 1):
        identities = [(r["code"], r["classification"]) for r in peers if r]
        agreed = next((pair for pair in identities if identities.count(pair) >= 2), None)
        if agreed:
            if agreed[0] in seen:
                raise ValueError("Duplicate classification unit")
            seen.add(agreed[0])
        row = peers[selected]
        if not row or row["nzd_per_100"] is None or (row["code"], row["classification"]) != agreed:
            name = " ".join(agreed) if agreed else "unverified classification"
            skipped.append(f"Schedule {selected + 1} row {index} ({name})")
            continue
        rows.append(row)
    if not rows:
        raise ValueError("No verifiable classification units")
    return rows, skipped, version.isoformat()


def lookup(argv, today=None):
    today = today or datetime.now(NZ).date()
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", type=tax_start, choices=YEARS, help="April start year or tax year, e.g. 2026/27")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--code", help="Five-digit classification unit")
    group.add_argument("--industry", help="Text in published industry name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        year = args.year or str(today.year - int(today.month < 4))
        if year not in YEARS:
            raise Invalid("Outside covered years. Specify --year 2025, 2026 or 2027.")
        if args.code is not None and not re.fullmatch("[0-9]{5}", args.code):
            raise Invalid("Use the five-digit classification unit")
        if args.industry is not None and not plain(args.industry):
            raise Invalid("Supply text or omit --industry")
        body, _, final_url = nzfetch.fetch_bytes(
            URL, allowed_hosts={"www.legislation.govt.nz"}, timeout=25, max_bytes=5_000_000)
        if final_url != URL:
            raise ValueError("Unexpected source redirect")
        page = body.decode("utf-8")
        if not page.strip():
            raise nzfetch.Blocked("Empty response from NZ Legislation. Try a home connection.")
        rows, skipped, date_label = parse(page, today, year)
        term = plain(args.industry)
        results = [r for r in rows if (not args.code or args.code == r["code"])
                   and industry_match(term, r["classification"])]
        if not results and skipped:
            raise ValueError("Cannot verify requested unit. Skipped " + ", ".join(skipped))
        if not results:
            raise Invalid("No matching classification unit. Omit filters for the full schedule.")
        meta = provenance(URL, PUBLISHER, licence=LICENCE, latest_data=date_label)
        meta.update(total=len(rows) + len(skipped), partial=bool(skipped), skipped=skipped,
                    skipped_count=len(skipped), returned=len(results), paging_complete=True, notice=NOTICE,
                    timezone="Pacific/Auckland", gst_included=False)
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
        first = data["results"][0]
        print(f"SL 2025/17 Schedule {first['schedule']} | {first['tax_year']} | "
              f"{meta['returned']} of {meta['total']} units | version {meta['latest_data']}")
        print(NOTICE)
        if meta["partial"]:
            print("Partial results. Skipped", meta["skipped_count"], *meta["skipped"])
        for row in data["results"]:
            print(row["code"], row["classification"], row["nzd_per_100"], sep=" | ")
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
