#!/usr/bin/env python3
"""Read the ABS 2021 Census summary for one four-digit Postal Area."""
import argparse
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

BASE = "https://www.abs.gov.au/census/find-census-data/quickstats/2021/"
OWNER = "Australian Bureau of Statistics"
TERMS = "CC BY 4.0 https://www.abs.gov.au/website-privacy-copyright-and-disclaimer#copyright-and-creative-commons (ABS summary reformatted)"
BASIS = ("2021 Census snapshot. Postal Areas approximate postcodes. Counts may be adjusted for privacy. "
         "Median rent excludes rent-free dwellings.")
TABLES = {
    "qsPeople": {
        "People": "people",
        "Male": "male_percent",
        "Female": "female_percent",
        "Median age": "median_age_years",
    },
    "qsFamilies": {
        "Families": "families",
        "Average number of children per family": None,
        "for families with children": "average_children_per_family_with_children",
        "for all households (a)": "average_children_per_household",
    },
    "qsDwelling": {
        "All private dwellings": "private_dwellings",
        "Average number of people per household": "average_people_per_household",
        "Median weekly household income": "median_household_income_aud_per_week",
        "Median monthly mortgage repayments": "median_mortgage_repayments_aud_per_month",
        "Median weekly rent (b)": "median_rent_aud_per_week",
        "Average number of motor vehicles per dwelling": "average_motor_vehicles_per_dwelling",
    },
}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def number(field, text):
    integer = r"(?:0|[1-9][0-9]{0,2}(?:,[0-9]{3})*)"
    if field.endswith("_percent"):
        if re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]+)?%", text) and float(text[:-1]) <= 100:
            return float(text[:-1])
    elif field.startswith("average_"):
        if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", text):
            return float(text)
    elif re.fullmatch((r"\$" if "_aud_" in field else "") + integer, text):
        return int(text.lstrip("$").replace(",", ""))
    raise ValueError(f"{field} unavailable or changed")


def parse_page(page, code):
    payload, = re.findall(r'<script id="data" type="application/json">(.*?)</script>', page, re.S)
    area, = re.findall(r'<h1 class="abs-layout-title">([^<]+)</h1>', page)
    expected = dict(cycle="2021", geographyTypeCode="POA", geographyAreaCode="POA" + code,
                    isIndigenous=False, isMigrant=False)
    if (json.loads(payload) != expected or not re.fullmatch(code + r"(?:, | crosses )[A-Z/]+", area)
            or ">2021 Census All persons QuickStats<" not in page
            or "(b) For 2021, median weekly rent calculations exclude dwellings being occupied rent-free." not in page
            or 'rel="next"' in page):
        raise ValueError("Unexpected geography, year, scope, rent definition or paging")
    tables = re.findall(r'<table class="summaryTable (\w+)">(.*?)</table>', page, re.S)
    if [name for name, _ in tables] != list(TABLES):
        raise ValueError("Missing or changed summary tables")
    result = dict(postcode=code, area_code="POA" + code, area=area)
    for name, table in tables:
        rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
        if len(rows) != len(TABLES[name]) or len(rows) != table.count("<tr"):
            raise ValueError(f"Unexpected row count in {name}")
        for row, (label, field) in zip(rows, TABLES[name].items()):
            match = re.fullmatch(r"\s*<th\b[^>]*>([^<]+)</th>\s*<td>(.*?)</td>\s*", row, re.S)
            if not match or match[1] != label:
                raise ValueError(f"Changed row for {label}")
            if field:
                result[field] = number(field, match[2].strip())
            elif html.unescape(re.sub(r"<[^>]*>", "", match[2])).strip() != "null":
                raise ValueError("Changed family summary")
    return result


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("postcode")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"[0-9]{4}", args.postcode):
            raise InputError("Supply exactly four digits, including any leading zero")
        url += "POA" + args.postcode
        page = nzfetch.fetch_text(url, allowed_hosts={"www.abs.gov.au"}, timeout=12, max_bytes=1_000_000)
        row = parse_page(page, args.postcode)
        return result_envelope([row], {**provenance(url, OWNER, licence=TERMS), "latest_data": "2021",
                                       "basis": BASIS, "total": 1, "complete": True})
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        if exc.status == 404 and not exc.limited:
            code, message = 2, "ABS returned 404 for this 2021 Postal Area"
        else:
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                                  retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify ABS 2021 QuickStats: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        row = data["results"][0]
        print("ABS | {area} | {area_code} | 1 of 1".format(**row), data["meta"]["basis"])
        for key, value in list(row.items())[3:]:
            print(key.replace("_", " ").replace("aud", "AUD"), value)
        print("{source_url} | retrieved {retrieved_at}".format(**data["meta"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
