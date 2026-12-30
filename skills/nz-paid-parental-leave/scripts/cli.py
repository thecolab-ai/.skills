#!/usr/bin/env python3
"""Read Inland Revenue's gross weekly paid parental leave limits."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

ROOT = "https://www.ird.govt.nz/paid-parental-leave/working-out-your-entitlement/"
PUBLISHER = "Inland Revenue"
LICENCE = "© Crown copyright, Inland Revenue, CC BY 4.0 with exceptions"
RATE = re.compile(r"1 July ([0-9]{4}) to 30 June ([0-9]{4}) ?[-–] \$([1-9][0-9]*(?:\.[0-9]{2})?) a week")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def group_name(value):
    name = plain(value)
    return "employees" if name == "employee" else name.replace(" ", "-")


def payment_notes(page):
    notes = {}
    for key, title in (("multiple_births", "Multiple births"),
                       ("mixed_income", "Employee and self-employed income")):
        block = re.search(r"<h2>" + title + r"</h2>((?:\s*<p>.*?</p>)+)", page, re.S)
        if block:
            notes[key] = " ".join(html.unescape(re.sub("<[^>]+>", " ", block[1])).split())
    return notes


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def schedule(page, kind, limit):
    label = "The" if kind == "employees" else "Your"
    heading = f"<p>{label} {limit} paid parental leave payment (before tax) is:</p>"
    blocks = re.findall(re.escape(heading) + r"\s*<ul>(.*?)</ul>", page, re.S)
    if len(blocks) != 1 or blocks[0].count("<li") != blocks[0].count("</li>"):
        raise ValueError(f"Missing or incomplete {limit} list")
    items = re.findall(r"<li>(.*?)</li>", blocks[0], re.S)
    if not items or len(items) != blocks[0].count("<li"):
        raise ValueError(f"Changed {limit} list")
    rates = {}
    skipped = []
    first_row = {}
    for i, item in enumerate(items, 1):
        text = " ".join(html.unescape(re.sub("<[^>]+>", "", item)).split())
        start = re.match(r"1 July ([0-9]{4})\b", text)
        if not start or not int(start[1]):
            skipped.append(f"{limit} row {i} ({text[:80]})")
            continue
        year = int(start[1])
        if year in rates:
            if rates[year] is not None:
                skipped.append(f"{limit} row {first_row[year]} ({year}, duplicate dates)")
            skipped.append(f"{limit} row {i} ({year}, duplicate dates)")
            rates[year] = None
            continue
        first_row[year] = i
        match = RATE.fullmatch(text)
        if not match or int(match[2]) != year + 1:
            skipped.append(f"{limit} row {i} ({text[:80]})")
            rates[year] = None
        else:
            amount = match[3]
            rates[year] = amount if "." in amount else amount + ".00"
    if not any(rates.values()):
        raise ValueError(f"Unrecognised {limit} schedule")
    return rates, skipped, len(items) - len(rates)


def parse(page, kind, today):
    visible = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", page)).split())
    if re.search(r"service unavailable|temporarily unavailable|under maintenance|could not load", visible, re.I):
        raise ValueError("IRD schedule unavailable")
    if ("</html>" not in page or
            re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\s|["']?)next\b|(?:[?&]|&amp;)page=\d""", page, re.I)):
        raise ValueError("Incomplete or paginated IRD page")
    dates = re.findall(r'<span class="ir-latest-date-value">([^<]+)</span>', page)
    if len(dates) != 1:
        raise ValueError("Missing or repeated IRD update date")
    updated = datetime.strptime(dates[0], "%d %b %Y").date()
    if updated > today:
        raise ValueError("Future IRD update date")
    highs, skipped, unplaced = schedule(page, kind, "maximum")
    lows = {}
    if kind == "self-employed":
        lows, bad, unplaced_lows = schedule(page, kind, "minimum")
        unplaced = min(unplaced, unplaced_lows)
        skipped.extend(bad)
    elif "minimum paid parental leave payment (before tax)" in page:
        raise ValueError("Check new employee minimum schedule")
    years = highs.keys() | lows.keys()
    valid_years = [y for y in years if highs.get(y) or lows.get(y)]
    missing = set(range(min(2022, min(valid_years)), max(valid_years) + 1)) - years
    # Only an undated or duplicate entry can account for an absent year.
    if len(missing) > unplaced:
        raise ValueError("Missing July–June period")
    rows = []
    for year in sorted(years, reverse=True):
        if (year in highs and highs[year] is None) or (year in lows and lows[year] is None):
            continue
        if year not in highs or (lows and year not in lows):
            skipped.append(f"{year}–{year + 1} (missing limit)")
            continue
        if lows and float(lows[year]) > float(highs[year]):
            skipped.append(f"{year}–{year + 1} (minimum exceeds maximum)")
            continue
        row = dict(group=kind, start=date(year, 7, 1).isoformat(), end=date(year + 1, 6, 30).isoformat(),
                   maximum_nzd_per_week=highs[year])
        if lows:
            row["minimum_nzd_per_week"] = lows[year]
        rows.append(row)
    if not rows:
        raise ValueError("No complete IRD payment periods")
    return updated.isoformat(), rows, skipped


def fetch_page(url):
    body, _, final_url = nzfetch.fetch_bytes(url, allowed_hosts={"www.ird.govt.nz"}, timeout=10, max_bytes=500_000)
    final = urlsplit(final_url)
    expected = urlsplit(url)
    if (final.scheme != "https" or final.netloc.lower() not in (expected.netloc, expected.netloc + ":443")
            or final.path.removesuffix("/") != expected.path or final.query):
        raise ValueError("Unexpected redirect away from the requested page")
    return body.decode("utf-8", "replace")


def lookup(argv, today=None):
    today = today or datetime.now(NZ).date()
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("group", type=group_name, choices=["employees", "self-employed"])
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument("--on", help="NZ date YYYY-MM-DD, defaults to today")
    filters.add_argument("--history", action="store_true", help="all listed periods")
    parser.add_argument("--json", action="store_true")
    url = ROOT + "employees"
    try:
        args = parser.parse_args(argv)
        url = ROOT + args.group
        selected = re.sub("[\u2010-\u2015\u2212]", "-", args.on) if args.on is not None else today.isoformat()
        try:
            if date.fromisoformat(selected).isoformat() != selected:
                raise ValueError()
        except ValueError:
            raise Invalid("Supply a valid YYYY-MM-DD date")
        page = fetch_page(url)
        updated, rows, skipped = parse(page, args.group, today)
        results = [r for r in rows if args.history or r["start"] <= selected <= r["end"]]
        meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=updated)
        meta.update(payment_notes(page))
        if skipped:
            meta.update(skipped_count=len(skipped), skipped_rows=skipped, paging_complete=False)
            meta["warning"] = f"Skipped {len(skipped)} schedule entries: " + ", ".join(skipped)
            if not results:
                return error_envelope(6, "Cannot verify date. " + meta["warning"], meta)
        if not results:
            raise Invalid(f"Outside the published periods {rows[-1]['start']} to {rows[0]['end']}")
        meta.update(total_periods=len(rows), returned=len(results), paging_complete=not skipped,
                    on=None if args.history else selected, timezone="Pacific/Auckland", basis="NZD per week before tax")
        if (today - date.fromisoformat(updated)).days > 400 or today.isoformat() > rows[0]["end"]:
            meta["warning"] = (meta.get("warning", "") + " Schedule expired or page update over 400 days old.").strip()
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
        return error_envelope(code, message, provenance(url, PUBLISHER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"Inland Revenue | {meta['basis']} | {meta['returned']} of {meta['total_periods']} periods")
        if meta.get("warning"):
            print(meta["warning"])
        for key in ("multiple_births", "mixed_income"):
            if key in meta:
                print(meta[key])
        for r in data["results"]:
            minimum = f" | minimum ${r['minimum_nzd_per_week']}" if "minimum_nzd_per_week" in r else ""
            print(f"{r['group']} | {r['start']} to {r['end']} NZ | maximum ${r['maximum_nzd_per_week']}{minimum}")
        print(f"{meta['source_url']} | Updated {meta['latest_data']} | Retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
