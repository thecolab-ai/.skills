#!/usr/bin/env python3
"""Read ATO Medicare levy surcharge and private health insurance rebate tables."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.ato.gov.au/individuals-and-families/medicare-and-private-health-insurance/"
OWNER = "Australian Taxation Office"
TERMS = "ATO copyright notice https://www.ato.gov.au/about-ato/using-our-website/copyright-notice"
PAGES = {
    "surcharge": "medicare-levy-surcharge/medicare-levy-surcharge-income-thresholds-and-rates",
    "rebate": "private-health-insurance-rebate/income-thresholds-and-rates-for-the-private-health-insurance-rebate",
}
TIERS = ["Base tier", "Tier 1", "Tier 2", "Tier 3"]
AGES = ["Under 65 years old", "65 – 69 years old", "70 years old and over"]
DOLLAR = r"\$([1-9][0-9]{0,2}(?:,[0-9]{3})+)"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", fragment)).split())


def periods(kind, value):
    if kind == "surcharge":
        value = value.replace("-", "–")
        if not re.fullmatch(r"20[0-9]{2}–[0-9]{2}", value) or (int(value[:4]) + 1) % 100 != int(value[-2:]):
            raise InputError("Supply the income year as YYYY-YY")
        return value, None
    try:
        paid = datetime.strptime(value, "%Y-%m-%d").date()
        if paid.isoformat() != value:
            raise ValueError
    except ValueError:
        raise InputError("Supply the premium payment date as YYYY-MM-DD") from None
    start = paid.year if paid.month >= 7 else paid.year - 1
    year = f"{start}–{(start + 1) % 100:02d}"
    window = (f"1 April {start + 1} to 30 June {start + 1}" if 4 <= paid.month <= 6 else
              f"1 July {start} to 31 March {start + 1}")
    return year, window


def read_table(tables, caption, header, labels):
    matches = [t for t in tables if clean(t).startswith(caption + " ")]
    if not matches:
        raise InputError(f"No published ATO table found for {caption}")
    table, = matches
    title, = re.findall(r"<caption>(.*?)</caption>", table, re.S)
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if clean(title) != caption or len(rows) != len(labels) + 1 or len(rows) != table.count("<tr"):
        raise ValueError("Unexpected caption or number of rows")
    if [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)] != [header, *TIERS]:
        raise ValueError("Changed tier headings")
    values = []
    for row, label in zip(rows[1:], labels):
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        heading, = re.findall(r"<th\b[^>]*>(.*?)</th>", row, re.S)
        if clean(heading) != label or len(cells) != len(TIERS) or row.count("<t") != 5:
            raise ValueError(f"Changed row for {label}")
        values.append(cells)
    return values


def check_bounds(bands):
    previous = None
    for value, pattern in zip(bands, [DOLLAR + " or less", DOLLAR + " – " + DOLLAR,
                                      DOLLAR + " – " + DOLLAR, DOLLAR + " or more"]):
        match = re.fullmatch(pattern, value)
        if not match:
            raise ValueError("Missing or changed income range")
        amounts = [int(x.replace(",", "")) for x in match.groups()]
        if previous is not None and (amounts[0] != previous + 1 or amounts[-1] < amounts[0]):
            raise ValueError("Overlapping or missing income bands")
        previous = amounts[-1]


def parse_page(page, year, window, today):
    stamp, = re.findall(r'data-testid="date"[^>]*>(.*?)</p>', page, re.S)
    updated = datetime.strptime(clean(stamp), "Last updated %d %B %Y").date()
    tables = re.findall(r"<table>(.*?)</table>", page, re.S)
    if updated > today or not tables or len(tables) != page.count("<table") or 'rel="next"' in page:
        raise ValueError("Future page date or incomplete tables")
    name = "Medicare levy surcharge" if window else "MLS"
    note = f"The family income threshold is increased by $1,500 for each {name} dependent child after the first child."
    if note not in clean(page):
        raise ValueError("Changed family threshold condition")
    if window:
        single, family = read_table(tables, f"Income thresholds for {year}", "Family status",
                                    ["Single", "Family (see Note 1 )"])
        caption = f"Rebate rates effective from {window}"
        rates = read_table(tables, caption, "Rebate if the oldest person covered by the policy is:", AGES)
    else:
        caption = "MLS income thresholds and rates " + ("" if year == "2022–23" else "for ") + year
        single, family, rate = read_table(tables, caption, "Threshold",
                                          ["Single threshold", "Family threshold", "Medicare levy surcharge"])
        rates = [rate]
    check_bounds(single)
    check_bounds(family)
    results = []
    for i, tier in enumerate(TIERS):
        values = [r[i] for r in rates]
        if not all(re.fullmatch(r"\d{1,2}(?:\.\d+)?%", v) for v in values):
            raise ValueError("Missing or invalid percentage")
        row = dict(tier=tier, single_aud=single[i], family_aud=family[i])
        if window:
            row["rebate_by_oldest_person_covered"] = dict(zip(AGES, values))
        else:
            row["medicare_levy_surcharge"] = values[0]
        results.append(row)
    return results, dict(latest_data=updated.isoformat(), income_year=year, caption=caption,
                         family_condition=note, total=len(results), complete=True)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=PAGES)
    parser.add_argument("period", help="YYYY-YY for surcharge or YYYY-MM-DD for rebate")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url += PAGES[args.command]
        year, window = periods(args.command, args.period)
        page = nzfetch.fetch_text(url, timeout=12, max_bytes=2_000_000, allowed_hosts={"www.ato.gov.au"})
        rows, notes = parse_page(page, year, window, datetime.now(ZoneInfo("Australia/Sydney")).date())
        return result_envelope(rows, {**provenance(url, OWNER, licence=TERMS), **notes})
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except ValueError as exc:
        code, message = 6, f"Cannot verify ATO insurance tiers: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("ATO | {income_year} | {caption} | {total} tiers".format(**info))
        print(info["family_condition"])
        for row in data["results"]:
            print("{tier} | single AUD {single_aud} | family AUD {family_aud}".format(**row))
            if "medicare_levy_surcharge" in row:
                print("  Medicare levy surcharge", row["medicare_levy_surcharge"])
            else:
                for age, rate in row["rebate_by_oldest_person_covered"].items():
                    print("  Oldest person covered", age, "| rebate", rate)
        print("{source_url} | updated {latest_data} | retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
