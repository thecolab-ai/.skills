#!/usr/bin/env python3
"""Read MBIE's rolling annual International Visitor Survey expenditure and stay estimates."""
import argparse
from datetime import date, datetime
import json
import math
from pathlib import Path
import sys
from urllib.parse import urlsplit
import unicodedata
import re
import html

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

HOST = "teic.mbie.govt.nz"
URL = f"https://{HOST}/ste/data/views/theEconomy/demand/IVSAnnual/ivsAnnualSummary.json"
PRODUCT_URL = f"https://{HOST}/ste/data/views/theEconomy/demand/IVSAnnual/ivsAnnualProductSpend.json"
DASHBOARD = f"https://{HOST}/teiccategories/datareleases/ivs-annual/"
OWNER = "Ministry of Business, Innovation and Employment"
RIGHTS = "Crown copyright. MBIE general CC BY 4.0, IVS download CC BY 3.0 NZ. Summary licence unspecified."
MEASURES = {
    "Total spend": "total_spend_nzd",
    "Mean spend per visitor": "mean_spend_per_visitor_nzd",
    "Median spend per visitor": "median_spend_per_visitor_nzd",
    "Mean daily spend per visitor": "mean_daily_spend_per_visitor_nzd",
    "Median daily spend per visitor": "median_daily_spend_per_visitor_nzd",
    "Mean length of stay": "mean_stay_days",
    "Median length of stay": "median_stay_days",
}
GROUPS = {"Country": "All countries", "Travel purpose": "All purposes"}
ALIASES = {
    "Country": {"united kingdom": "UK", "united states": "USA", "united states of america": "USA",
                "us": "USA", "u.s.": "USA", "u.s.a.": "USA", "u.k.": "UK"},
    "Travel purpose": {"holiday": "Holiday / vacation", "vacation": "Holiday / vacation",
                       "vfr": "Visiting friends / relatives",
                       "visiting friends and relatives": "Visiting friends / relatives",
                       "visiting friends or relatives": "Visiting friends / relatives"},
}
PRODUCTS = {"Accommodation", "Eating out", "Shopping", "Vehicle rental", "Entertainment",
            "Retail food and drink", "Tour/package", "Other", "Other transport", "Domestic flights", "Day cruise"}
NOTE = ("Rolling 12-month survey estimates without uncertainty intervals in this file. "
        "Country of residence and main travel purpose are separate breakdowns. Do not add them "
        "or their totals together. Keep the published Asia label. China is not separate in all periods. "
        "MBIE revised 2024 weights but did not revise 2023.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def unique_fields(pairs):
    # A repeated market or Value key would otherwise silently replace the first observation.
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate survey field")
    return fields


def read_source(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000,
        accept="application/json,*/*", expect_json=True)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() not in (requested.netloc, requested.netloc + ":443")
            or landed.path not in (requested.path, requested.path + "/")
            or landed.query):
        raise ValueError("Unexpected destination or changed request parameters")
    return json.loads(body.decode("utf-8", "replace"), object_pairs_hook=unique_fields)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def periods(payload, today, products=False):
    if not isinstance(payload, list) or len(payload) != 2 or not all(isinstance(p, dict) for p in payload):
        raise ValueError("Expected survey metadata and a single data object")
    info, content = payload
    if (info.get("publisher") != "MBIE" or info.get("datasetName") != "International Visitor Survey"
            or set(content) != {"data"} or any(info.get(k) for k in ("next", "nextPage", "hasMore"))
            or info.get("totalPages", 1) != 1):
        raise ValueError("Unexpected or paged survey")
    published = datetime.strptime(str(info.get("publishingDate")), "%Y-%m-%d %H:%M:%S").date()
    data = content["data"]
    if not isinstance(data, dict) or (not products and set(data) != MEASURES.keys()):
        raise ValueError("Survey measures changed")
    dates = set()
    for series in ([data] if products else data.values()):
        if not isinstance(series, dict) or not series:
            raise ValueError("Missing annual series")
        for end in series:
            if date.fromisoformat(end).isoformat() != end or end[5:] not in ("03-31", "06-30", "09-30", "12-31"):
                raise ValueError("Unexpected year end")
            dates.add(end)
    latest = date.fromisoformat(max(dates))
    if not latest <= published <= today:
        raise ValueError("Future or inconsistent survey release")
    return published, sorted(dates), data


def observations(records, group, measure, skipped):
    values = {}
    if not isinstance(records, list):
        return values
    for i, record in enumerate(records, 1):
        name = record.get("Category") if isinstance(record, dict) else None
        if not isinstance(name, str) or not name.strip() or "\ufffd" in name:
            skipped.append(f"{group} {measure} row {i}")
            continue
        name = name.strip()
        value = record.get("Value")
        valid = (set(record) == {"Category", "Value"} and type(value) in (float, int)
                 and value >= 0 and (type(value) is int or math.isfinite(value)))
        # Every measure has its own sort order. Never choose between duplicates.
        values[name] = value if valid and name not in values else None
    return values


def parse(data, end):
    rows, skipped, totals = [], [], {}
    for group, total in GROUPS.items():
        by_name = {}
        for measure, field in MEASURES.items():
            period = data[measure].get(end, {})
            if not isinstance(period, dict) or set(period) - GROUPS.keys():
                raise ValueError("Unexpected visitor breakdown")
            values = observations(period.get(group), group, measure, skipped)
            for name, value in values.items():
                by_name.setdefault(name, {})[field] = value
        if total not in by_name:
            skipped.append(f"{group}: {total}")
        totals[group] = by_name.get(total, {})
        for name, values in by_name.items():
            fields = {field: values.get(field) for field in MEASURES.values()}
            missing = [field for field, value in fields.items() if value is None]
            if missing:
                skipped.append(f"{group} {name}: " + ", ".join(missing))
            if len(missing) != len(fields):
                rows.append(dict(breakdown=group, category=name, **fields))
    for field in MEASURES.values():
        a, b = (t.get(field) for t in totals.values())
        if a is not None and b is not None and a != b:
            raise ValueError(f"National results disagree for {field}")
    if not rows:
        raise ValueError("No verifiable visitor estimates")
    return rows, skipped


def product_rows(data, end):
    period = data[end]
    if not isinstance(period, dict) or set(period) != GROUPS.keys():
        raise ValueError("Unexpected product breakdown")
    rows, skipped, national = [], [], {}
    for group, total in GROUPS.items():
        categories = period[group]
        if not isinstance(categories, dict):
            raise ValueError("Unexpected product categories")
        if total not in categories:
            skipped.append(f"{group}: {total}")
        seen = set()
        for index, (category, records) in enumerate(categories.items(), 1):
            if not category.strip() or "\ufffd" in category:
                skipped.append(f"{group} category {index}")
                continue
            key = plain(category.replace("/", " "))
            if key in seen:
                raise ValueError("Ambiguous product category")
            seen.add(key)
            label = f"{group} {category}"
            if not isinstance(records, list) or not records:
                skipped.append(label)
                continue
            unidentified = []
            values = observations(records, label, "product", unidentified)
            missing = sorted(PRODUCTS - values.keys())
            if missing and unidentified:
                unidentified[0] += " (missing labels: " + ", ".join(missing) + ")"
            else:
                skipped.extend(f"{label}: missing {name}" for name in missing)
            skipped.extend(unidentified)
            for name, value in values.items():
                if name not in PRODUCTS or value is None:
                    skipped.append(f"{label}: {name}")
                    continue
                if category == total and national.setdefault(name, value) != value:
                    raise ValueError(f"National results disagree for {name}")
                rows.append(dict(breakdown=group, category=category, product=name, spend_nzd=value))
    if not any(row["product"] != "Other" for row in rows):
        raise ValueError("No verifiable product spend")
    return rows, skipped


def match_category(rows, group, term):
    def normalise(value):
        return plain(value.replace("/", " "))

    candidates = [r for r in rows if r["breakdown"] == group]
    key = normalise(term)
    exact = [r for r in candidates if key and normalise(r["category"]) == key]
    if exact:
        return exact
    alias = ALIASES[group].get(key)
    return [r for r in candidates if r["category"] == alias]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year-ended", help="rolling year ending YYYY-MM-DD, default latest")
    parser.add_argument("--products", action="store_true", help="show spending by product instead of survey summary")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--country", type=str.strip, help="country of residence or market, e.g. UK or United Kingdom")
    group.add_argument("--purpose", type=str.strip, help="travel purpose, e.g. Holiday or Business")
    parser.add_argument("--json", action="store_true")
    url = PRODUCT_URL if "--products" in argv else URL
    meta = provenance(url, OWNER, licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        payload = read_source(url)
        today = datetime.now(NZ).date()
        published, dates, data = periods(payload, today, args.products)
        warning = NOTE
        if (today - date.fromisoformat(dates[-1])).days > 210:
            warning = "Latest survey period ended over 210 days ago. " + warning
        end = dates[-1] if args.year_ended is None else args.year_ended
        if end not in dates:
            raise Invalid("Choose a year end from " + ", ".join(dates))
        rows, skipped = product_rows(data, end) if args.products else parse(data, end)
        total = len(rows)
        for group, term in (("Country", args.country), ("Travel purpose", args.purpose)):
            if term is None:
                continue
            rows = match_category(rows, group, term)
            if not rows:
                if skipped:
                    raise ValueError("Category cannot be verified in partial survey")
                raise Invalid(f"No matching {group} label for this period. Use the full list.")
        meta = provenance(url, OWNER, licence=RIGHTS, latest_data=dates[-1])
        meta.update(dashboard=DASHBOARD, year_ended=end, available_year_ends=dates, published=published.isoformat(),
                    units="NZD" if args.products else "NZD and days", total=total, returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), warning=warning)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.IncompleteResponse, nzfetch.ResponseTooLarge)):
            code = 6
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify survey: {exc}", meta)


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(result.get("error", {}).get("code", 0))
