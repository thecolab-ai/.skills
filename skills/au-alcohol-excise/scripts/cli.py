#!/usr/bin/env python3
"""Look up ATO alcohol excise rates by delivery date and tariff item."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URL = ("https://www.ato.gov.au/businesses-and-organisations/gst-excise-and-indirect-taxes/"
       "excise-on-alcohol/excise-duty-rates-for-alcohol")
PAGING = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=[\s"'])|next(?=[\s>]))|[?&]page=""", re.I)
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


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def normalise_date(value):
    return re.sub(r"[‐-―−]", "-", value.strip().strip("‘’“”'\""))


def fetch(url):
    body, media, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.ato.gov.au"}, timeout=12, max_bytes=2_000_000, expect_json=False)
    if final != url or media.partition(";")[0].strip().lower() != "text/html":
        raise ValueError("Unexpected redirect or content type")
    return body.decode("utf-8")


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


def read_table(table, number, name, codes, skipped):
    caption, = re.findall(r"<caption>(.*?)</caption>", table, re.S)
    if plain(clean(caption)) != plain(f"Table {number}: Alcohol rates – {name}"):
        raise ValueError("Unexpected rate table")
    header, *rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    label = "item" if number == 2 else "subitem"
    unit, description, previous, current = cells(header, True)
    if (unit != f"Tariff {label} Unit: $ per litre of alcohol" or description != "Description"
            or table.count("<tr") != len(rows) + 1):
        raise ValueError("Changed tariff unit, column or row")
    rates = {}
    errors = {}
    published = {}
    expected = codes.split()
    if len(rows) != len(expected):
        raise ValueError("Changed tariff row count")
    for index, (code, row) in enumerate(zip(expected, rows)):
        try:
            item, text, before, after = cells(row)
            if item != code:
                raise ValueError("Unexpected tariff")
            # Compare readable cells even if the other column or description is damaged.
            valid = True
            for column, rate in enumerate((before, after)):
                if re.fullmatch(r"[1-9]\d{0,3}\.\d\d|Free", rate):
                    published.setdefault((item, column), set()).add(rate)
                else:
                    valid = False
            if not valid:
                raise ValueError("Invalid excise rate")
            if not text.endswith(".") or len(text) < 20:
                raise ValueError("Missing description")
            if item in ("1.1", "1.5", "1.10"):
                if "less than 8 litres / 8 48 litres (inclusive) and not" not in plain(text):
                    raise ValueError("Changed beer container list")
            if expected.count(code) == 2:
                marker = ("over 48 litres" if index == expected.index(code)
                          else "8 48 litres (inclusive) and designed")
                if marker not in plain(text):
                    raise ValueError("Changed beer container")
            rates[index] = (item, text, before, after, name)
        except ValueError as exc:
            errors[index] = str(exc)
    conflicts = {item for (item, _), values in published.items() if len(values) > 1}
    for index, code in enumerate(expected):
        if code in conflicts:
            errors[index] = "conflicting rates"
        if index in errors:
            skipped.append(f"Table {number} row {index + 1} (tariff {code}): {errors[index]}")
            rates.pop(index, None)
    return (previous, current), list(rates.values())


def parse_page(page, delivered, today):
    stamp, = re.findall(r'data-testid="date"[^>]*>(.*?)</p>', page, re.S)
    updated = datetime.strptime(clean(stamp), "Last updated %d %B %Y").date()
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if (clean(title) != "Excise duty rates for alcohol" or updated > today or PAGING.search(page)
            or not page.rstrip().endswith("</html>") or BEER not in clean(page.split("<table", 1)[0])
            or len(tables) != page.count("<table")):
        raise ValueError("Changed ATO page, date or beer note")
    if sum("alcohol rates" in plain(clean(t.split("</caption>")[0])) for t in tables) != 3:
        raise ValueError("Changed number of alcohol rate tables")
    skipped = []
    schedules = set()
    rows = []
    for i, (name, codes) in enumerate(TABLES.items(), 1):
        if i > len(tables):
            raise ValueError("Missing excise table")
        headers, rates = read_table(tables[i - 1], i, name, codes, skipped)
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
    data = [dict(tariff=item, description=text, category=name, rate=after if recent else before,
                 previous_rate=before, current_rate=after)
            for item, text, before, after, name in rows]
    return data, dict(latest_data=updated.isoformat(), delivery_date=delivered.isoformat(),
                      period=current if recent else previous, unit="AUD per litre of alcohol",
                      beer_note=BEER, open_ended=recent, previous_period=previous, current_period=current,
                      skipped=skipped, skipped_count=len(skipped))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("delivered", type=normalise_date, help="Australian delivery date YYYY-MM-DD")
    parser.add_argument("--tariff", type=lambda s: s.strip().strip("‘’“”'\""), choices=ITEMS)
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
        page = fetch(url)
        rows, meta = parse_page(page, delivered, today)
        selected = [r for r in rows if args.tariff is None or r["tariff"] == args.tariff]
        if not selected:
            raise ValueError("Cannot verify requested tariff. " + " / ".join(meta["skipped"]))
        meta.update(total=len(rows) + meta["skipped_count"], returned=len(selected), complete=not meta["skipped"],
                    warning="Simplified tariff tables. No classification or eligibility decision.")
        if meta["skipped"]:
            meta["warning"] += f" Skipped {meta['skipped_count']}: " + " / ".join(meta["skipped"])
        if meta["open_ended"]:
            meta["warning"] += " No end date printed. Later changes unknown."
        return result_envelope(selected, dict(provenance(url, OWNER, licence=TERMS), **meta))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.UnexpectedReply as exc:
        code, message = 6, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, OverflowError) as exc:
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
        print("Published columns:", info["previous_period"], "|", info["current_period"])
        for row in data["results"]:
            print(row["tariff"], row["rate"], info["unit"] if row["rate"] != "Free" else "", row["description"])
            print("  {category} | previous {previous_rate} | current {current_rate}".format(**row))
        print("{source_url} | updated {latest_data} | retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
