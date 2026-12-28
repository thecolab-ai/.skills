#!/usr/bin/env python3
"""Read Australian Bankwest credit card pricing by product name."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "open-api.bankwest.com.au"
BASE = "https://" + HOST + "/bwpublic/cds-au/v1/banking/products"
URL = BASE + "?effective=CURRENT&product-category=CRED_AND_CHRG_CARDS&page-size=100"
OWNER = "Bankwest"
RIGHTS = "Public Consumer Data Right product data. General redistribution rights unconfirmed."
NOTE = ("Current product disclosures only. Existing accounts can differ. Annual lending rates and "
        "transaction fees use decimal fractions. Amounts and credit limits in AUD. Keep introductory "
        "terms, eligibility, discounts, minimum charges and ongoing rates together. Missing terms unknown.")
REQUIRED_RATES = {"PURCHASE", "CASH_ADVANCE", "BALANCE_TRANSFER"}
BENEFITS = ("ADDITIONAL_CARDS", "INSURANCE", "BONUS_REWARDS", "LOYALTY_PROGRAM",
            "COMPLEMENTARY_PRODUCT_DISCOUNTS", "DIGITAL_WALLET")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def request_key(url):
    parts = urlsplit(url)
    params = sorted(parse_qsl(parts.query, keep_blank_values=True))
    if parts.path.removesuffix("/") == urlsplit(BASE).path and ("page", "1") in params:
        params.remove(("page", "1"))
    return parts.scheme, parts.netloc.lower(), parts.path.removesuffix("/"), params


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=True, accept="application/json,*/*", **options)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested resource")
    return json.loads(body.decode("utf-8"))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch(url, version):
    return fetch_json(url, headers={"x-v": str(version)}, allowed_hosts={HOST},
                      timeout=12, max_bytes=1_000_000)


def stamp(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                        r"(?:\.[0-9]+)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value):
        raise ValueError("Invalid product time")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def number(value, fraction=False):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value) or (fraction and Decimal(value) >= 1):
        raise ValueError("Invalid amount or rate")
    return Decimal(value)


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Unreadable product text")
    return value


def validate_fee(fee):
    text(fee["name"])
    text(fee["feeType"])
    text(fee["additionalInfo"])
    if fee["currency"] != "AUD":
        raise ValueError("Unexpected fee currency")
    method = fee["feeMethodUType"]
    if method == "fixedAmount":
        number(fee[method]["amount"])
    elif method == "rateBased" and fee[method]["rateType"] == "TRANSACTION":
        number(fee[method]["rate"], fraction=True)
        for limit in fee[method].get("amountRange", {}).values():
            number(limit)
    else:
        raise ValueError("Unknown fee method")
    if "feeCap" in fee:
        number(fee["feeCap"])
        text(fee["feeCapPeriod"])
    for discount in fee.get("discounts", []):
        text(discount["description"])
        if discount["discountMethodUType"] == "fixedAmount":
            number(discount["fixedAmount"]["amount"])


def card(item, listed, url):
    for key in ("productId", "name", "brand", "lastUpdated", "effectiveFrom", "effectiveTo",
                "productCategory", "isTailored"):
        if item.get(key) != listed.get(key):
            raise ValueError(f"Product detail disagrees on {key}")
    rates, fees = item["lendingRates"], item["fees"]
    if not all(isinstance(item[k], list) and item[k] for k in
               ("lendingRates", "fees", "constraints", "eligibility", "features")):
        raise ValueError("Missing card disclosures")
    kinds, offers = Counter(), set()
    for rate in rates:
        kind = text(rate["lendingRateType"])
        kinds[kind] += 1
        number(rate["rate"], fraction=True)
        text(rate["additionalInfo"])
        if kind == "INTRODUCTORY":
            term = text(rate["additionalValue"])
            if not re.fullmatch(r"P[1-9][0-9]*[DMY]", term):
                raise ValueError("Invalid introductory period")
            # Equal terms can apply separately to transfers and purchases.
            offer = json.dumps({k: v for k, v in rate.items() if k != "rate"}, sort_keys=True)
            if offer in offers:
                raise ValueError("Repeated introductory terms")
            offers.add(offer)
    if any(kinds[k] != 1 for k in REQUIRED_RATES):
        raise ValueError("Missing or repeated ongoing rate")
    for fee in fees:
        validate_fee(fee)
    names = [plain(f["name"]) for f in fees]
    if len(set(names)) != len(names) or not {"annual fee", "cash advance fee", "balance transfer fee"} <= set(names):
        raise ValueError("Missing or repeated card fee")
    annual = fees[names.index("annual fee")]
    if annual["feeMethodUType"] != "fixedAmount" or annual["additionalValue"] != "P1Y":
        raise ValueError("Unexpected annual fee basis")
    minimum, = [c for c in item["constraints"] if c["constraintType"] == "MIN_LIMIT"]
    if number(minimum["additionalValue"]) <= 0:
        raise ValueError("Invalid minimum credit limit")
    for rule in item["eligibility"]:
        text(rule["eligibilityType"])
    features, skipped_features = [], []
    for pos, feature in enumerate(item["features"], 1):
        kind = feature["featureType"]
        if kind in BENEFITS:
            # Never present an offer without its conditions. Pricing is independent.
            try:
                text(feature.get("additionalInfo"))
                text(feature.get("additionalValue"))
                if "\ufffd" in json.dumps(feature, ensure_ascii=False):
                    raise ValueError
            except ValueError:
                skipped_features.append(dict(position=pos, name=kind, reason="Incomplete benefit disclosure"))
                continue
        elif kind not in ("INTEREST_FREE", "INTEREST_FREE_TRANSFERS", "BALANCE_TRANSFERS"):
            continue
        features.append(feature)
    result = {k: item[k] for k in ("productId", "name", "lastUpdated", "additionalInformation",
                                    "lendingRates", "fees", "constraints", "eligibility")}
    if not text(result["additionalInformation"]["overviewUri"]).startswith("https://www.bankwest.com.au/"):
        raise ValueError("Unexpected product link")
    if "\ufffd" in json.dumps([result, features], ensure_ascii=False):
        raise ValueError("Unreadable card details")
    return dict(result, source_url=url, features=features, skipped_features=skipped_features,
                retrieved_at=datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"))


def catalogue(page, url=URL):
    items, meta = page["data"]["products"], page["meta"]
    if (not isinstance(items, list) or type(meta["totalRecords"]) is not int or meta["totalRecords"] != len(items)
            or type(meta["totalPages"]) is not int or meta["totalPages"] != int(bool(items))
            or not isinstance(page["links"]["self"], str) or request_key(page["links"]["self"]) != request_key(url)
            or "next" in page["links"] or "prev" in page["links"]
            or (not items and (set(page) != {"data", "links", "meta"} or set(page["links"]) != {"self"}
                               or set(page["data"]) != {"products"} or set(meta) != {"totalRecords", "totalPages"}))
            or "errors" in page or "error" in page):
        raise ValueError("Incomplete Bankwest card catalogue")
    return items


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="part of a card name")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        term = plain(args.name)
        if args.name is not None and not term:
            raise Invalid("Enter a card name or omit --name")
        items = catalogue(fetch(URL, 5))
        now = datetime.now(timezone.utc)
        counts = Counter(p["productId"] for p in items if isinstance(p, dict) and isinstance(p.get("productId"), str))
        rows, skipped, warnings = [], [], []
        for pos, p in enumerate(items, 1):
            name = f"Product {pos}"
            try:
                name = text(p["name"])
                key = p["productId"]
                if (not re.fullmatch(r"[A-Za-z0-9_-]+", key) or counts[key] != 1 or p["brand"] != OWNER
                        or p["productCategory"] != "CRED_AND_CHRG_CARDS" or p["isTailored"] is not False):
                    raise ValueError("Unverified or duplicate card identity")
                updated = stamp(p["lastUpdated"])
                if (updated > now or "effectiveFrom" in p and stamp(p["effectiveFrom"]) > now
                        or "effectiveTo" in p and stamp(p["effectiveTo"]) <= now):
                    raise ValueError("Future or expired card")
                # The public rates table uses family names without the tier.
                full = plain(name)
                family = re.sub(r" (?:platinum|world) mastercard$", " mastercard", full)
                if term not in full and term not in family:
                    continue
                url = BASE + "/" + key
                try:
                    detail = fetch(url, 7)
                except nzfetch.FetchError as exc:
                    if exc.limited or exc.status not in (404, 410):
                        raise
                    raise ValueError(f"Product detail HTTP {exc.status}") from exc
                if ("error" in detail or "errors" in detail
                        or ("links" in detail and request_key(text(detail["links"]["self"])) != request_key(url))):
                    raise ValueError("Incomplete or mismatched product response")
                rows.append(card(detail["data"], p, url))
                for missing in rows[-1]["skipped_features"]:
                    warnings.append(f"{name}: skipped {missing['name']} feature with incomplete conditions or value.")
                if now - updated > timedelta(days=90):
                    warnings.append(f"{name} was updated over 90 days ago. Check current pricing.")
            except (KeyError, ValueError, TypeError, AttributeError, OverflowError) as exc:
                skipped.append(dict(position=pos, name=name, reason=str(exc)))
        meta = provenance(URL, OWNER, licence=RIGHTS)
        missing_features = sum(len(row["skipped_features"]) for row in rows)
        meta.update(total=len(items), returned=len(rows), paging_complete=True, partial=bool(skipped or missing_features),
                    skipped_feature_count=missing_features,
                    skipped_count=len(skipped), skipped=skipped, warnings=warnings, note=NOTE)
        if not items:
            meta["note"] = "No current cards listed. Availability unknown. " + NOTE
            return result_envelope([], meta)
        if not rows:
            if skipped:
                return error_envelope(6, "No verified match in incomplete card data", meta)
            raise Invalid("No matching current Bankwest credit card")
        meta["latest_data"] = max((r["lastUpdated"] for r in rows), key=stamp)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=RIGHTS),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        code, message = 6, f"Cannot verify Bankwest cards: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=RIGHTS))


if __name__ == "__main__":
    data = lookup(sys.argv[1:])
    print(json.dumps(data, ensure_ascii=False, indent=None if "--json" in sys.argv else 2))
    sys.exit(data.get("error", {}).get("code", 0))
