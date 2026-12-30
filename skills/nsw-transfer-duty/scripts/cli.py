#!/usr/bin/env python3
"""Read NSW property transfer duty schedules by financial year."""
import argparse
import unicodedata
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from provenance import provenance, result_envelope, error_envelope
import nzfetch

NEXT_PAGE = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=\s|["'])|next(?=\s|>))""", re.I)

OWNER = "Revenue NSW"
URL = ("https://www.revenue.nsw.gov.au/taxes-duties-levies-royalties/transfer-duty/"
       "understanding-transfer-duty/calculate-transfer-duty")
PAST = URL + "/past-thresholds-and-rates"
TERMS = "© State of New South Wales. Unamended personal, in-house or non-commercial use only."
NOTE = ("Published AUD schedules only. Premium duty concerns residential property above the threshold. "
        "Check mixed use and large land rules. Excludes concessions and surcharge purchaser duty.")
DATE_BASIS = "To determine your rate year, use: the contract date, or the date of transfer if there is no contract."
GENERAL = ["Thresholds for dutiable value", "Transfer duty rates"]
PREMIUM = ["Premium threshold for dutiable value", "Premium rate"]
HISTORICAL = ["Period", "Dutiable property value", "Premium rates"]
MONEY = r"\$(?:0|[1-9]\d{0,2}(?:,\d{3})*)"
RATE = r"\$\d{1,2}\.\d{2} for every \$100"
TABLE = r"<table\b[^>]*>.*?</table>"


def plain(text, dash=" "):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", dash, text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def table(raw, headings):
    root = ET.fromstring(raw.replace("&nbsp;", " "))
    if [node.tag for node in root] != ["thead", "tbody"] or len(root[0]) != 1:
        raise ValueError("Unexpected table sections")
    values = []
    for row, tag in [(root[0][0], "th"), *((r, "td") for r in root[1])]:
        # A dropped rate cell leaves the band intact. Never infer a missing boundary.
        if tag == "td" and len(row) == len(headings) - 1:
            ET.SubElement(row, "td")
        if (row.tag != "tr" or [c.tag for c in row] != [tag] * len(headings)
                or any("colspan" in c.attrib or "rowspan" in c.attrib for c in row)):
            raise ValueError("Incomplete duty table")
        values.append([" ".join(" ".join(c.itertext()).split()) for c in row])
    if values.pop(0) != headings or not values:
        raise ValueError("Missing or changed rate headings")
    return values


def number(text):
    return int(text[1:].replace(",", ""))


def schedule(start, rows, premium, skipped):
    initial = len(skipped)
    result = []
    previous = None
    if len(rows) < 2:
        raise ValueError("Incomplete transfer duty scale")
    for i, (band, rate) in enumerate(rows):
        if i == len(rows) - 1:
            if band != f"Over {previous}":
                raise ValueError("Missing or changed upper bracket")
        else:
            low, high = band.split(" to ")
            if (not re.fullmatch(MONEY, low) or not re.fullmatch(MONEY, high) or number(high) <= number(low)
                    or number(low) != (number(previous) + 1 if previous else 0)):
                raise ValueError("Overlapping or missing duty brackets")
        if previous is None:
            pattern = RATE + r" \((?:the minimum is |minimum )" + MONEY + r"\)"
            if start == "2023-07-01":
                pattern += " Minimum duty of " + MONEY + " prior to 1 February 2024"
        else:
            pattern = MONEY + " plus " + RATE + " over " + re.escape(previous)
        if not re.fullmatch(pattern, rate):
            skipped.append(f"{start} general {band}")
        else:
            result.append(dict(effective_from=start, kind="general", dutiable_value=band, duty_rate=rate))
        if i < len(rows) - 1:
            previous = high
    threshold, rate = premium
    amount = threshold.removeprefix("Over ")
    if (not re.fullmatch(MONEY, amount) or number(amount) <= number(previous)
            or not re.fullmatch(MONEY + " plus " + RATE + " over " + re.escape(amount) + r"\.?", rate)):
        skipped.append(f"{start} premium")
    else:
        result.append(dict(effective_from=start, kind="premium", dutiable_value=threshold, duty_rate=rate))
    if len(skipped) - initial > 1:
        raise ValueError("Multiple unverifiable rates in duty scale")
    return result


def archived(page, year, skipped):
    titles = re.findall(r"<h3>(From [^<]+)</h3>\s*(?:(?!<h3>|<table).)*?(" + TABLE + ")", page, re.S)
    blocks = dict(titles)
    if len(titles) != len(blocks) or len(titles) != page.count("<h3>From "):
        raise ValueError("Missing or duplicate rate tables")
    raw, = [t for t in re.findall(TABLE, page, re.S) if "Premium rates" in t]
    rates = table(raw, HISTORICAL)
    premiums = {date: (value, rate) for date, value, rate in rates if date.startswith("From ")}
    if len(premiums) != sum(r[0].startswith("From ") for r in rates) or premiums.keys() != blocks.keys():
        raise ValueError("Premium periods differ from general rates")
    starts = {datetime.strptime(k, "From %d %B %Y").date(): k for k in blocks}
    if len(starts) != len(blocks):
        raise ValueError("Duplicate effective date in archived schedules")
    selected = sorted(d for d in starts if d.year - (d.month < 7) == year)
    if (not selected or selected[0].isoformat() != f"{year}-07-01"
            or (year == 2021 and "From 1 February 2022" not in blocks)):
        raise ValueError("Missing archived schedule for requested year")
    results = []
    for day in selected:
        key = starts[day]
        threshold, rate = premiums[key]
        # A historical threshold must explicitly say "Over". Treat the rate
        # as unverifiable without that qualifier, just like a missing cell.
        premium = (threshold, rate) if threshold.startswith("Over ") else ("", "")
        results.extend(schedule(day.isoformat(), table(blocks[key], GENERAL), premium, skipped))
    return results


def parse(page, year, current, today, details=None):
    page = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "<html" in page.lower() and "</html>" not in page.lower():
        raise ValueError("Incomplete Revenue NSW page")
    skipped = []
    (stamp, label), = re.findall(r'Last updated: <time datetime="([\d-]+)">([^<]+)</time>', page)
    updated = datetime.strptime(label, "%d %B %Y").date()
    if (updated.isoformat() != stamp or updated > today or updated.year < year
            or NEXT_PAGE.search(page) or 'class="pagination' in page):
        raise ValueError("Unexpected update date or paging")
    if current:
        general, premium = re.findall(TABLE, page, re.S)
        period = f"{year}/{year+1} financial year"
        if (page.count("The rates for the " + period) != 1
                or page.count("The premium threshold and rate for the " + period) != 1):
            raise ValueError("Current schedules stale or inconsistent")
        extra, = table(premium, PREMIUM)
        rows = schedule(f"{year}-07-01", table(general, GENERAL), extra, skipped)
    else:
        rows = archived(page, year, skipped)
    if details is not None:
        details.update(skipped=skipped, skipped_count=len(skipped))
        visible = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", page)).split())
        if DATE_BASIS in visible:
            details["rate_year_basis"] = DATE_BASIS
    return rows, stamp


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.revenue.nsw.gov.au"}, timeout=14, max_bytes=700000,
        expect_json=False)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source or filters")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", help="YYYY-YY or YYYY/YYYY starting in 2019, or current")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        latest = today.year - (today.month < 7)
        # Preserve separators so malformed dates cannot collapse into a valid year.
        label = plain(args.year, dash="/")
        if label == "current":
            year = latest
        elif match := re.fullmatch(r"(\d{4})(?: | ?/ ?)(\d{2}|\d{4})", label):
            start, end = match.groups()
            year = int(start)
            if not 2019 <= year <= latest or end not in (str(year + 1), f"{(year+1) % 100:02d}"):
                raise InputError("Use a financial year from 2019-20 through the current year")
        else:
            raise InputError("Use YYYY-YY, YYYY/YYYY or current")
        url = URL if year == latest else PAST
        page = fetch(url)
        details = {}
        rows, stamp = parse(page, year, year == latest, today, details)
        meta = dict(provenance(url, OWNER, licence=TERMS), latest_data=stamp, page_updated=stamp,
                    financial_year=f"{year}-{(year+1) % 100:02d}", currency="AUD", scope=NOTE,
                    total=len(rows) + details["skipped_count"], returned=len(rows),
                    complete_page=not details["skipped"], **details)
        if details["skipped"]:
            meta["scope"] += f" Incomplete schedule. Skipped {details['skipped_count']}: " + ", ".join(details["skipped"])
        return result_envelope(rows, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except (ValueError, KeyError, TypeError, AttributeError, ET.ParseError) as exc:
        code, message = 6, f"Cannot verify NSW duty schedule: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print("Revenue NSW | {financial_year} | updated {page_updated} | {returned} of {total} rows".format(**data["meta"]))
        print(data["meta"]["scope"])
        if "rate_year_basis" in data["meta"]:
            print(data["meta"]["rate_year_basis"])
        for row in data["results"]:
            print("{effective_from} | {kind} | {dutiable_value} | {duty_rate}".format(**row))
        print("{source_url} | retrieved {retrieved_at}".format(**data["meta"]))
        print(TERMS)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
