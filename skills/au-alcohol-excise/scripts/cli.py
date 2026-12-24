#!/usr/bin/env python3
"""Look up ATO alcohol excise rates by delivery date and tariff item."""
import argparse
import html
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URL = ("https://www.ato.gov.au/businesses-and-organisations/gst-excise-and-indirect-taxes/"
       "excise-on-alcohol/excise-duty-rates-for-alcohol")
OWNER = "Australian Taxation Office"
TERMS = "ATO copyright notice https://www.ato.gov.au/about-ato/using-our-website/copyright-notice"
BEER = "Excise duty on beer is payable on the alcohol content above 1.15% by volume in your finished product."
TABLES = {
    "beer": "1.1 1.2 1.2 1.5 1.6 1.6 1.10 1.11 1.11 1.15 1.16",
    "Other excisable beverages not exceeding 10% by volume of alcohol": "2",
    "Spirits and other excisable beverages exceeding 10% by volume of alcohol": "3.1 3.2 3.5 3.6 3.7 3.8 3.10",
}
ITEMS = list(dict.fromkeys(" ".join(TABLES.values()).split()))


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    fragment = re.sub(r"</li>\s*<li>", " / ", fragment)
    return " ".join(html.unescape(re.sub("<[^>]+>", "", fragment)).split())


def cells(row, header=False):
    found = re.findall(r"<(t[hd])\b[^>]*>(.*?)</\1>", row, re.S)
    if row.count("<t") != 4 or [tag for tag, _ in found] != ["th"] + ["th" if header else "td"] * 3:
        raise ValueError("Unexpected tariff columns")
    return [clean(value) for _, value in found]


def read_table(table, number, name, codes):
    caption, = re.findall(r"<caption>(.*?)</caption>", table, re.S)
    if clean(caption) != f"Table {number}: Alcohol rates – {name}":
        raise ValueError("Unexpected rate table")
    header, *rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    label = "item" if number == 2 else "subitem"
    unit, description, previous, current = cells(header, True)
    if (unit != f"Tariff {label} Unit: $ per litre of alcohol" or description != "Description"
            or table.count("<tr") != len(rows) + 1):
        raise ValueError("Changed tariff unit, column or row")
    rates = []
    seen = {}
    for expected, row in zip(codes.split(), rows, strict=True):
        item, text, before, after = cells(row)
        if item != expected or not text.endswith(".") or len(text) < 20:
            raise ValueError("Unexpected tariff or missing description")
        if item in ("1.1", "1.5", "1.10") and "less than 8 litres / 8–48 litres (inclusive) and not" not in text:
            raise ValueError("Changed beer container list")
        if not all(re.fullmatch(r"[1-9]\d{0,3}\.\d\d|Free", rate) for rate in (before, after)):
            raise ValueError("Invalid excise rate")
        if item in seen:
            if (seen[item] != (before, after) or "over 48 litres" not in rates[-1][1]
                    or "8–48 litres (inclusive) and designed" not in text):
                raise ValueError("Conflicting beer rows")
        seen[item] = before, after
        rates.append((item, text, before, after))
    return (previous, current), rates


def parse_page(page, delivered, today):
    stamp, = re.findall(r'data-testid="date"[^>]*>(.*?)</p>', page, re.S)
    updated = datetime.strptime(clean(stamp), "Last updated %d %B %Y").date()
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if (clean(title) != "Excise duty rates for alcohol" or updated > today or 'rel="next"' in page
            or not page.rstrip().endswith("</html>") or BEER not in clean(page.split("<table", 1)[0])
            or len(tables) != page.count("<table") or page.count("Alcohol rates &ndash;") != 3):
        raise ValueError("Changed ATO page, date or beer note")
    schedules = set()
    rows = []
    for i, (name, codes) in enumerate(TABLES.items(), 1):
        if i > len(tables):
            raise ValueError("Missing excise table")
        headers, rates = read_table(tables[i-1], i, name, codes)
        schedules.add(headers)
        rows.extend(rates)
    (previous, current), = schedules
    start, end = previous.split(" to ")
    first = datetime.strptime(start, "From %d %B %Y").date()
    last = datetime.strptime(end, "%d %B %Y").date()
    change = datetime.strptime(current, "From %d %B %Y").date()
    if first > last or last + timedelta(days=1) != change or change.month not in (2, 8):
        raise ValueError("Changed date columns")
    if delivered < first:
        raise InputError(f"Published coverage starts {first}")
    recent = delivered >= change
    # Avoid carrying an open column into the next indexation month.
    cutoff = date(change.year + 1, 2, 1) if change.month == 8 else date(change.year, 8, 1)
    if delivered >= cutoff:
        raise ValueError("No verified rate for the next indexation cycle")
    data = [dict(tariff=item, description=text, rate=after if recent else before)
            for item, text, before, after in rows]
    return data, dict(latest_data=updated.isoformat(), delivery_date=delivered.isoformat(),
                      period=current if recent else previous, unit="AUD per litre of alcohol",
                      beer_note=BEER, open_ended=recent)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("delivered", help="Australian delivery date YYYY-MM-DD")
    parser.add_argument("--tariff", choices=ITEMS)
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        try:
            delivered = date.fromisoformat(args.delivered)
        except ValueError as exc:
            raise InputError("Supply the delivery date as YYYY-MM-DD") from exc
        if delivered > today or delivered.isoformat() != args.delivered:
            raise InputError("Use YYYY-MM-DD through today in Sydney")
        page = nzfetch.fetch_text(url, timeout=12, max_bytes=2_000_000, allowed_hosts={"www.ato.gov.au"})
        rows, meta = parse_page(page, delivered, today)
        selected = [r for r in rows if args.tariff is None or r["tariff"] == args.tariff]
        meta.update(total=len(rows), returned=len(selected), complete=True,
                    warning="Simplified tariff tables. No classification or eligibility decision.")
        if meta["open_ended"]:
            meta["warning"] += " No end date printed. Later changes unknown."
        return result_envelope(selected, dict(provenance(url, OWNER, licence=TERMS), **meta))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except ValueError as exc:
        code, message = 6, f"Cannot verify ATO alcohol excise rates: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("ATO | delivery {delivery_date} | {period} | {returned}/{total} rows".format(**info))
        print(info["warning"])
        print(info["beer_note"])
        for row in data["results"]:
            print(row["tariff"], row["rate"], info["unit"] if row["rate"] != "Free" else "", row["description"])
        print("{source_url} | updated {latest_data} | retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
