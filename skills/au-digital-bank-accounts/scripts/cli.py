#!/usr/bin/env python3
"""Read one bank's current transaction and savings accounts by product name."""
import unicodedata
from urllib.parse import parse_qs, urlsplit
import html
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

BANKS = {
    "ing": ("id.ob.ing.com.au", "ING"),
    "macquarie": ("api.macquariebank.io", "Macquarie Bank Limited"),
    "ubank": ("public.cdr-api.86400.com.au", "ubank"),
    "up": ("api.up.com.au", "Up"),
}
CATEGORY = "TRANS_AND_SAVINGS_ACCOUNTS"
QUERY = "?effective=CURRENT&product-category=" + CATEGORY + "&page-size=100"
NOTICE = ("Product reference data only. No personal quote. Rates are decimal fractions, not percentages. "
          "Keep conditions, tiers, durations and currency with each component. Do not add components. "
          "Missing or empty fields are unknown. Check the bank's current terms before relying on them.")
RIGHTS = "Public Consumer Data Right product reference data. General reuse rights unconfirmed."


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


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Missing timestamp offset")
    return dt


def nonblank(value):
    return isinstance(value, str) and value.strip() and "\ufffd" not in value


def identifier(record):
    value = record.get("productId") if isinstance(record, dict) else None
    return value if nonblank(value) and re.fullmatch(r"[a-zA-Z0-9_-]+", value) else None


def check_catalogue_links(payload, url, empty):
    # Macquarie reports paging links without the product filters, even for zero pages.
    links = payload["links"]
    bank = urlsplit(url)
    expected = parse_qs(bank.query)
    pages = {"self": "1", "first": "1", "last": "0" if empty else "1"}
    required = {"self"}
    if bank.hostname == BANKS["macquarie"][0]:
        expected = {"page-size": expected["page-size"]}
        required = set(pages)
    if not required.issubset(links):
        raise ValueError("Missing account catalogue links")
    if empty and (set(payload) != {"data", "meta", "links"} or set(payload["data"]) != {"products"}
                  or set(payload["meta"]) != {"totalRecords", "totalPages"} or set(links) != required):
        raise ValueError("Unrecognised empty account catalogue")
    for key, value in links.items():
        if key not in pages or not nonblank(value):
            raise ValueError("Unexpected account catalogue link")
        link = urlsplit(value)
        query = parse_qs(link.query, keep_blank_values=True)
        if ((link.scheme, link.netloc, link.path) != (bank.scheme, bank.netloc, bank.path)
                or query.pop("page", ["1"]) != [pages[key]] or query != expected):
            raise ValueError("Catalogue link differs from the requested accounts")


def catalogue(payload, brand, now, url):
    meta, records = payload["meta"], payload["data"]["products"]
    if (not isinstance(records, list) or type(meta["totalRecords"]) is not int
            or meta["totalRecords"] != len(records) or type(meta["totalPages"]) is not int
            or meta["totalPages"] != (1 if records else 0)
            or not isinstance(payload["links"], dict) or "next" in payload["links"] or "errors" in payload):
        raise ValueError("Paginated or incomplete account catalogue")
    check_catalogue_links(payload, url, empty=not records)
    counts = Counter(map(identifier, records))
    rows, skipped = [], []
    for pos, item in enumerate(records, 1):
        key = identifier(item)
        try:
            if not key or counts[key] > 1:
                raise ValueError("Missing or repeated product ID")
            if (item["brand"] != brand or item["productCategory"] != CATEGORY
                    or not nonblank(item["name"]) or type(item["isTailored"]) is not bool):
                raise ValueError("Unexpected product or brand")
            timestamp(item["lastUpdated"])
            if ("effectiveFrom" in item and timestamp(item["effectiveFrom"]) > now
                    or "effectiveTo" in item and timestamp(item["effectiveTo"]) <= now):
                raise ValueError("Outside published effective dates")
            rows.append(item)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            skipped.append(dict(position=pos, product_id=key, reason=str(exc)))
    if records and not rows:
        raise ValueError("No verifiable accounts")
    return rows, skipped


def objects(data, field):
    values = data.get(field, [])
    if not isinstance(values, list) or any(not isinstance(v, dict) for v in values):
        raise ValueError(f"Unverified {field}")
    return values


def number(value):
    return isinstance(value, str) and re.fullmatch(r"-?\d+(?:\.\d+)?", value)


def check_conditions(component):
    for condition in objects(component, "applicabilityConditions"):
        if not nonblank(condition.get("rateApplicabilityType")):
            raise ValueError("Unverified rate condition")


def detail(payload, selected, warnings, now, endpoint):
    if "links" in payload:
        links = payload["links"]
        if (not isinstance(links, dict) or "next" in links or "prev" in links
                or links.get("self") not in (endpoint, endpoint + "/")):
            raise ValueError("Unexpected product detail links")
    item = payload["data"]
    if type(item.get("isTailored")) is not bool:
        raise ValueError("Invalid tailored flag")
    for field in ("brand", "productCategory", "name", "productId", "lastUpdated", "isTailored", "effectiveTo"):
        if item.get(field) != selected.get(field):
            raise ValueError(f"Product detail differs from catalogue on {field}")
    if item.get("effectiveFrom") != selected.get("effectiveFrom"):
        start = timestamp(item["effectiveFrom"])
        listed = timestamp(selected["effectiveFrom"])
        if start > now or start.astimezone(timezone.utc).date() != listed.astimezone(timezone.utc).date():
            raise ValueError("Inconsistent product start date")
        warnings.append(f"Start times differ. Catalogue {selected['effectiveFrom']}, detail {item['effectiveFrom']}.")
    rates = objects(item, "depositRates")
    fees = objects(item, "fees")
    for pos, rate in enumerate(rates, 1):
        if not nonblank(rate.get("depositRateType")) or not number(rate["rate"]):
            raise ValueError("Unverified deposit rate")
        if rate["depositRateType"] == "INTRODUCTORY":
            # Compare only explicit durations, not the interest payment frequency.
            duration = re.fullmatch(r"P([0-9]+)M", str(rate.get("additionalValue")))
            stated = re.search(r"\b(?:for (?:a period of )?|first )(\d+) months?\b",
                               str(rate.get("additionalInfo")), re.I)
            if duration and stated and duration[1].lstrip("0") != stated[1].lstrip("0"):
                warnings.append(f"{item['name']} depositRates entry {pos}: introductory duration differs. "
                                f"additionalValue {duration[0]}, additionalInfo mentions {stated[1]} months. "
                                "Duration unverified.")
        for tier in objects(rate, "tiers"):
            if (not nonblank(tier.get("unitOfMeasure")) or not number(tier.get("minimumValue"))
                    or ("maximumValue" in tier and not number(tier["maximumValue"]))):
                raise ValueError("Unverified rate tier")
            check_conditions(tier)
        check_conditions(rate)
    for fee in fees:
        if not nonblank(fee.get("name")) or not fee.get("feeType") or not fee.get(fee["feeMethodUType"]):
            raise ValueError("Unverified fee")
        method = fee["feeMethodUType"]
        if method == "fixedAmount" and not number(fee[method].get("amount")):
            raise ValueError("Unverified fee amount")
        if method == "rateBased" and not number(fee[method].get("rate")):
            raise ValueError("Unverified fee rate")
    if item["isTailored"]:
        warnings.append("Bank marks this product as tailored.")
    if not rates:
        warnings.append("No deposit rate components supplied. Rate unknown.")
    if not fees:
        warnings.append("No fee entries supplied. Fees unknown.")
    return {k: v for k, v in item.items() if k != "cardArt"}


def fetch(url, host, version):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={host}, headers={"x-v": str(version)},
                                         accept="application/json,*/*", expect_json=True,
                                         timeout=18, max_bytes=2_000_000)
    actual, expected = urlsplit(final), urlsplit(url)
    query = parse_qs(actual.query, keep_blank_values=True)
    if expected.query and query.get("page") == ["1"]:
        del query["page"]
    if (actual.scheme != "https" or actual.hostname != host
            or actual.path.removesuffix("/") != expected.path or query != parse_qs(expected.query)):
        raise ValueError("Redirect changed the account query or product")
    return json.loads(body.decode("utf-8"))


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("bank", choices=BANKS)
    parser.add_argument("account", nargs="?", help="exact name or unique name fragment, omit to list")
    parser.add_argument("--json", action="store_true", help="compact JSON")
    url = "https://id.ob.ing.com.au/cds-au/v1/banking/products"
    owner = "Australian bank product reference data"
    try:
        args = parser.parse_args(argv)
        host, owner = BANKS[args.bank]
        base = f"https://{host}/cds-au/v1/banking/products"
        url = base + QUERY
        term = plain((args.account or ""))
        if args.account is not None and not term:
            raise Invalid("Blank account name")
        payload = fetch(url, host, 5)
        now = now or datetime.now(timezone.utc)
        rows, skipped = catalogue(payload, owner, now, url)
        warnings = []
        if not rows:
            results = []
            warnings.append("No accounts listed. Product availability unknown.")
        elif term:
            found = [r for r in rows if term == plain(r["name"])]
            if not found and skipped:
                raise ValueError("Incomplete catalogue. List accounts and use an exact verified name.")
            found = found or [r for r in rows if term in plain(r["name"])]
            if not found:
                raise Invalid("No matching account. Omit the account name to list available products.")
            if len(found) > 1 and len({plain(r["name"]) for r in found}) > 1:
                raise Invalid("Ambiguous name. Use one of " + ", ".join(r["name"] for r in found))
            results = []
            for product in found:
                endpoint = base + "/" + product["productId"]
                response = fetch(endpoint, host, 7)
                if not isinstance(response, dict) or "errors" in response or "data" not in response:
                    raise ValueError("Unrecognised product response")
                product_warnings = []
                try:
                    row = detail(response, product, product_warnings, now, endpoint)
                except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
                    if len(found) == 1:
                        raise
                    skipped.append(dict(position=payload["data"]["products"].index(product) + 1,
                                        product_id=product["productId"], reason=str(exc)))
                    continue
                results.append(row)
                warnings.extend(product_warnings)
            if not results:
                raise ValueError("No verifiable product details")
            if len(found) == 1:
                url = endpoint
        else:
            results = [{k: v for k, v in item.items() if k != "cardArt"} for item in rows]
            warnings.append("Catalogue only. Supply a product name for rate and fee details.")
        for row in results:
            age = now - timestamp(row["lastUpdated"])
            if age < timedelta(0) or age > timedelta(days=90):
                warnings.append(f"{row['name']} has a future or over 90 day old product timestamp.")
        newest = max(results, key=lambda x: timestamp(x["lastUpdated"]))["lastUpdated"] if results else None
        m = provenance(url, owner, licence=RIGHTS, latest_data=newest)
        m.update(catalogue_url=base + QUERY, notice=NOTICE, warnings=warnings, partial=bool(skipped),
                 skipped=skipped, skipped_count=len(skipped), paging_complete=True,
                 total=payload["meta"]["totalRecords"], returned=len(results))
        return result_envelope(results, m)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, owner), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Unverified bank response: {exc}", provenance(url, owner))


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False, indent=None if "--json" in argv else 2))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
