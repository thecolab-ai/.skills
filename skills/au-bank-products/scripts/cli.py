#!/usr/bin/env python3
"""Read one Australian bank's current public Open Banking products or a listed product's terms."""
import html
import unicodedata
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

BANKS = {
    "commbank": ("CommBank", "https://api.commbank.com.au/public/cds-au/v1"),
    "anz": ("ANZ", "https://api.anz/cds-au/v1"),
    "nab": ("NAB", "https://openbank.api.nab.com.au/cds-au/v1"),
}
NOTICE = ("Bank product reference data only. Current pricing and completeness unknown. "
          "Missing or empty fields are unknown. Verify terms with the bank before relying on them.")
UNITS = ("Rates are decimal fractions (0.01 = 1%). Keep each tier and condition with its rate. "
         "See currency and unitOfMeasure on amounts. P1M means one month.")


def unique_fields(pairs):
    # A later duplicate could silently replace real records with an empty list.
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def fetch_json(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=True, **options)
    if request_key(final) != request_key(url):
        raise ValueError("Unexpected redirect, cannot verify requested data")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)


def request_key(url):
    """Allow a canonical slash and equivalent query encoding or ordering."""
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True, errors="strict")
    return (parts.scheme, parts.netloc.lower().removesuffix(":443"),
            parts.path.removesuffix("/"), sorted(query))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def read(url, version):
    reply = fetch_json(url, timeout=12, max_bytes=8_000_000, accept="application/json",
                       headers={"x-v": str(version)}, allowed_hosts=[urlsplit(url).hostname])
    if not isinstance(reply, dict) or reply.get("errors") or not isinstance(reply["data"], dict):
        raise ValueError("Invalid bank response")
    return reply


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Missing timestamp offset")
    return dt


def required(row, *fields):
    for key in fields:
        if not isinstance(row[key], str) or not row[key].strip():
            raise ValueError(f"Invalid {key}")


def validate(row):
    required(row, "productId", "name", "brand", "productCategory", "lastUpdated")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", row["productId"]) or type(row["isTailored"]) is not bool:
        raise ValueError("Invalid product identifier or tailoring flag")
    timestamp(row["lastUpdated"])
    now = datetime.now(timezone.utc)
    if ("effectiveFrom" in row and timestamp(row["effectiveFrom"]) > now or
            "effectiveTo" in row and timestamp(row["effectiveTo"]) <= now):
        raise ValueError("Product outside effective dates")


def verify_empty(reply, url, page):
    # All three banks report zero pages and only a self link for zero products.
    links = reply["links"]
    meta = reply["meta"]
    if (page != 1 or set(reply) != {"data", "links", "meta"} or reply["data"] != {"products": []}
            or set(meta) != {"totalRecords", "totalPages"}
            or any(type(value) is not int or value != 0 for value in meta.values())
            or not isinstance(links, dict) or set(links) != {"self"} or not isinstance(links["self"], str)
            or request_key(links["self"]) != request_key(url)):
        raise ValueError("Unverified empty product catalogue")


def catalogue(base, skipped):
    products = {}
    seen = set()
    prefix = f"{base}?effective=CURRENT&page-size=100&page="
    page = 1
    while True:
        url = prefix + str(page)
        reply = read(url, 5)
        total, pages = reply["meta"]["totalRecords"], reply["meta"]["totalPages"]
        rows = reply["data"]["products"]
        if type(total) is int and total == 0:
            verify_empty(reply, url, page)
            return {}, 1
        if (type(total) is not int or type(pages) is not int or not 1 <= pages <= 20 or
                total < pages or not isinstance(rows, list) or not rows or len(rows) > 100):
            raise ValueError("Empty or invalid catalogue")
        if page == 1:
            expected = (total, pages)
        if request_key(reply["links"]["self"]) != request_key(url):
            raise ValueError("Catalogue self link does not match the requested page")
        if expected != (total, pages) or bool(reply["links"].get("next")) != (page < pages):
            raise ValueError("Inconsistent catalogue pages")
        if page < pages and request_key(reply["links"]["next"]) != request_key(prefix + str(page + 1)):
            raise ValueError("Catalogue next link does not match the following page")
        for index, row in enumerate(rows, 1):
            pid = row.get("productId") if isinstance(row, dict) else None
            if isinstance(pid, str) and pid.strip():
                if pid in seen:
                    raise ValueError("Repeated product")
                seen.add(pid)
            try:
                validate(row)
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                label = f"page {page} product {index}"
                if isinstance(row, dict):
                    for key in ("productId", "name"):
                        value = row.get(key)
                        if isinstance(value, str) and value.strip():
                            label += " " + value
                skipped.append(label)
                continue
            products[row["productId"]] = row
        if page == pages:
            if not products or len(products) + len(skipped) != total:
                raise ValueError("Incomplete catalogue")
            return products, pages
        page += 1


def validate_conditions(item):
    conditions = item.get("applicabilityConditions", [])
    if not isinstance(conditions, list):
        raise ValueError("Invalid applicabilityConditions")
    for condition in conditions:
        required(condition, "rateApplicabilityType")


def validate_item(key, item):
    if not isinstance(item, dict) or not item:
        raise ValueError(f"Invalid {key} entry")
    if key in ("features", "constraints", "eligibility"):
        required(item, "eligibilityType" if key == "eligibility" else key[:-1] + "Type")
    if key in ("depositRates", "lendingRates"):
        required(item, key[:-1] + "Type", "rate")
        if not re.fullmatch(r"-?\d+(?:\.\d+)?", item["rate"]):
            raise ValueError("Invalid decimal rate")
        validate_conditions(item)
        tiers = item.get("tiers", [])
        if not isinstance(tiers, list):
            raise ValueError("Invalid tiers")
        for tier in tiers:
            required(tier, "name", "unitOfMeasure", "minimumValue")
            for bound in ("minimumValue", "maximumValue"):
                if bound in tier and not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", tier[bound]):
                    raise ValueError(f"Invalid tier {bound}")
            validate_conditions(tier)
    if key == "fees":
        required(item, "name", "feeType", "feeMethodUType")
        utype = item["feeMethodUType"]
        if utype == "variable" and item.get("variable") is None:
            return
        if not isinstance(item[utype], dict):
            raise ValueError("Invalid fee")


def detail(url, listed, skipped):
    reply = read(url, 7)
    if "links" in reply and request_key(reply["links"]["self"]) != request_key(url):
        raise ValueError("Product self link does not match the requested ID")
    row = reply["data"].copy()
    validate(row)
    if any(row[key] != listed[key] for key in ("productId", "name", "brand", "productCategory")):
        raise ValueError("Product differs from listing")
    for key in ("depositRates", "lendingRates", "fees", "eligibility", "constraints", "features"):
        if key not in row:
            continue
        values = row[key]
        if not isinstance(values, list):
            raise ValueError(f"Invalid {key}")
        good = []
        for index, item in enumerate(values, 1):
            try:
                validate_item(key, item)
            except (ValueError, KeyError, TypeError):
                # Never return a rate stripped of one of its conditions.
                label = f"{key} row {index}"
                if isinstance(item, dict):
                    label += " " + str(item.get("name") or item.get(key[:-1] + "Type") or "")
                skipped.append(label.strip())
            else:
                good.append(item)
        row[key] = good
    if not any(row.get(k) for k in ("depositRates", "lendingRates", "fees", "eligibility", "features")):
        raise ValueError("Missing or unreadable product details")
    row.pop("cardArt", None)
    return row


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("bank", choices=BANKS, type=str.lower)
    select = parser.add_mutually_exclusive_group()
    select.add_argument("--search", help="substring of product name or CDR category")
    select.add_argument("--id", help="exact productId returned by this bank")
    parser.add_argument("--json", action="store_true", help="compact JSON")
    owner, url = "Australian bank product data", BANKS["commbank"][1] + "/banking/products"

    def fail(code, message, retry=None):
        print(json.dumps(error_envelope(code, message, provenance(url, owner), retry_after=retry)))
        return code

    try:
        args = parser.parse_args(argv)
        owner, root = BANKS[args.bank]
        base = root + "/banking/products"
        url = base + "?effective=CURRENT&page-size=100&page=1"
        if args.id is not None and not re.fullmatch(r"[a-zA-Z0-9_-]+", args.id):
            return fail(2, "Expected a productId from this bank")
        if args.search is not None and not plain(args.search.replace("_", " ")):
            return fail(2, "Empty search")
    except ValueError as exc:
        return fail(2, str(exc))

    try:
        skipped = []
        products, pages = catalogue(base, skipped)
        catalogue_total = len(products) + len(skipped)
        if not products:
            rows = []
        elif args.id:
            if args.id not in products:
                if skipped:
                    return fail(6, "Cannot verify ID, skipped " + ", ".join(skipped))
                return fail(2, "ID absent from current catalogue. Recheck the bank and ID.")
            url = base + "/" + args.id
            rows = [detail(url, products[args.id], skipped)]
        else:
            query = plain(args.search)
            category = plain((args.search or "").replace("_", " "))
            fields = ("productId", "name", "productCategory", "brand", "lastUpdated",
                      "brandName", "description", "effectiveFrom", "effectiveTo", "isTailored", "additionalInformation")
            rows = [{k: p[k] for k in fields if k in p} for p in products.values()
                    if query in plain(p["name"]) or category in plain(p["productCategory"].replace("_", " "))]
            if not rows:
                if skipped:
                    return fail(6, "Cannot verify search, skipped " + ", ".join(skipped))
                return fail(2, "No current catalogue match. Try listing the bank without a filter.")
        latest = max((r["lastUpdated"] for r in rows), key=timestamp, default=None)
        meta = provenance(url, owner, latest_data=latest)
        meta.update(catalogue_total=catalogue_total, pages_read=pages, paging_complete=True,
                    returned=len(rows), mode="detail" if args.id else "catalogue", notice=NOTICE)
        if skipped:
            meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
            meta["notice"] += f" Skipped {len(skipped)}: " + ", ".join(skipped) + "."
        if args.id:
            meta["units"] = UNITS
        if owner == "CommBank":
            meta["verify"] = "See https://www.commbank.com.au/ for current product details."
        if not products:
            meta["notice"] = "None listed. Product availability unknown. " + NOTICE
        elif timestamp(latest) > datetime.now(timezone.utc):
            meta["date_warning"] = "Bank reports a future update timestamp. Freshness unknown."
        print(json.dumps(result_envelope(rows, meta), indent=None if args.json else 2, allow_nan=False))
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return fail(6, f"Invalid or incomplete {owner} product data: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
