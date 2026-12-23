#!/usr/bin/env python3
"""Read Australian luxury car tax thresholds and ATO fuel efficiency rules."""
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

URL = "https://www.ato.gov.au/tax-rates-and-codes/luxury-car-tax-rate-and-thresholds"
DEFINITIONS = ("https://www.ato.gov.au/businesses-and-organisations/gst-excise-and-indirect-taxes/"
               "luxury-car-tax/definitions-luxury-car-tax")
OWNER = "Australian Taxation Office"
TERMS = "ATO copyright notice https://www.ato.gov.au/about-ato/using-our-website/copyright-notice"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", fragment)).split())


def update_date(page, today):
    stamp, = re.findall(r"Last updated </strong>([^<]+)</p>", page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    if updated > today or 'rel="next"' in page:
        raise ValueError("Future date or paged ATO source")
    return updated


def thresholds(page, year, today):
    updated = update_date(page, today)
    text = clean(page)
    rate, = re.findall(r"over the LCT threshold attract an LCT rate of (\d{1,2}%) ", text)
    if ("only pay LCT on the amount that is over the threshold" not in text
            or "GST-inclusive value above these LCT thresholds" not in text
            or "except in certain circumstances" not in text):
        raise ValueError("Changed scope for LCT rate")
    table, = re.findall(r"<table>(.*?)</table>", page, re.S)
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if ("<caption>LCT thresholds</caption>" not in table or len(rows) < 2 or page.count("<table") != 1
            or len(rows) != table.count("<tr")
            or clean(rows[0]) != "Financial year Fuel-efficient vehicles Other vehicles"):
        raise ValueError("Incomplete or changed LCT table")
    values = {}
    for row in rows[1:]:
        stamp, = re.findall(r"<th>(.*?)</th>", row, re.S)
        key = clean(stamp).replace("–", "-")
        amounts = [clean(cell) for cell in re.findall(r"<td>(.*?)</td>", row, re.S)]
        if (len(amounts) != 2 or row.count("<t") != 3 or key in values
                or not all(re.fullmatch(r"\$[1-9]\d{1,2},\d{3}", x) for x in amounts)):
            raise ValueError("Missing or repeated threshold")
        values[key] = amounts
    newest = 2011 + len(values)
    if list(values) != [f"{i}-{(i+1)%100:02d}" for i in range(newest, 2011, -1)] or updated.year < newest:
        raise ValueError("Incomplete sequence of financial years")
    if year not in values:
        raise InputError(f"Year absent from ATO thresholds updated {updated}. No extrapolation.")
    efficient, other = values[year]
    result = dict(financial_year=year, fuel_efficient_threshold_aud=efficient,
                  other_vehicle_threshold_aud=other, published_lct_rate=rate,
                  scope="GST-inclusive thresholds. Rate concerns the amount over the threshold. Exceptions apply.")
    return result, dict(latest_data=updated.isoformat(), total=len(values), returned=1, complete=True)


def definition(page, today):
    updated = update_date(page, today)
    cell, = [r for r in re.findall(r"<tr>(.*?)</tr>", page, re.S)
             if re.search(r"<th>\s*<p>Fuel-efficient cars</p>\s*</th>", r)]
    value, = re.findall(r"<td>(.*?)</td>", cell, re.S)
    text = re.sub(r" +([,.])", r"\1", clean(value))
    # A missing comparator, number or exclusion can reverse the meaning.
    expected = (
        "From 1 July 2025, a fuel-efficient car is defined as a vehicle that has a fuel consumption that "
        "does not exceed 3.5 litres per 100 kilometres as a combined rating under the vehicle standards "
        "in force under section 12 of the Road Vehicle Standards Act 2018. "
        "Prior to 1 July 2025, a fuel-efficient car was defined as a vehicle with a fuel consumption "
        "that doesn't exceed 7 litres per 100 kilometres. "
        "However, the pre-1 July 2025 definition will apply to a car, if, before 1 July 2025: "
        "an entity made a supply or importation of the car, and the car was used in Australia for a "
        "purpose other than a purpose mentioned in subsection 9-5(1) of the LCT Act."
    )
    if updated.year < 2025 or value.count("<li>") != 2 or value.count("</li>") != 2 or text != expected:
        raise ValueError("Incomplete fuel-efficiency or transition rule")
    return text, updated.isoformat()


def fetch(url):
    return nzfetch.fetch_text(url, timeout=12, max_bytes=2_000_000, allowed_hosts={"www.ato.gov.au"})


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", help="YYYY-YY financial year")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        year = args.year.replace("–", "-")
        if not re.fullmatch(r"20[0-9]{2}-[0-9]{2}", year) or (int(year[:4]) + 1) % 100 != int(year[-2:]):
            raise InputError("Supply the financial year as YYYY-YY")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        row, notes = thresholds(fetch(url), year, today)
        meta = {**provenance(url, OWNER, licence=TERMS), **notes}
        url = DEFINITIONS
        row["fuel_efficiency_rules"], updated = definition(fetch(url), today)
        meta["definitions"] = provenance(url, OWNER, licence=TERMS, latest_data=updated)
        return result_envelope([row], meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Australia/Sydney time zone data unavailable"
    except ValueError as exc:
        code, message = 6, f"Cannot verify ATO LCT details: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("ATO LCT | 1 of {total} years | updated {latest_data} | retrieved {retrieved_at}".format(**info))
        for key, value in data["results"][0].items():
            print(key.replace("_", " ").replace("aud", "AUD"), value)
        print(info["source_url"])
        print("Definitions updated {latest_data} | retrieved {retrieved_at} | {source_url}".format(**info["definitions"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
