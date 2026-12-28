#!/usr/bin/env python3
"""Read published fixed term deposits by bank and exact term in months."""
import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

BANKS = {
    "bankwest": ("open-api.bankwest.com.au", "Bankwest", "Bankwest Term Deposit"),
    "mego": ("api.cds.mebank.com.au", "MEB", "ME Go Term Deposit"),
    "myboq": ("api.cds.boq.com.au", "BOQ", "myBOQ Term Deposit"),
}
QUERY = "?effective=CURRENT&product-category=TERM_DEPOSITS&page-size=100"
NOTICE = ("Annual rates as decimal fractions. PnM means n months. Match only fixed terms in additionalValue. "
          "Keep payment frequency, eligibility, AUD limits and early withdrawal conditions with rates. "
          "Missing details are unknown. Check the bank's terms for updates or specials.")
RIGHTS = "Public CDR product data. General redistribution rights unconfirmed."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def bank_key(text):
    """Compare user spellings only. Product identity checks remain exact."""
    text = unicodedata.normalize("NFKD", html.unescape(text)).casefold()
    return "".join(c for c in text if not unicodedata.combining(c)
                   and unicodedata.category(c) not in {"Cf", "Pd", "Pi", "Pf"}
                   and not c.isspace() and c not in "'\"ʻʼ−")


def timestamp(value):
    # fromisoformat normalises out-of-range offset minutes instead of rejecting them.
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                        r"(?:[.][0-9]+)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value):
        raise ValueError("Invalid product timestamp or timezone offset")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def select(page, name, brand, now):
    products, meta = page["data"]["products"], page["meta"]
    if (not isinstance(products, list) or not products
            or type(meta["totalRecords"]) is not int or type(meta["totalPages"]) is not int
            or meta["totalRecords"] != len(products)
            or meta["totalPages"] != 1 or page["links"].get("next")):
        raise ValueError("Empty or incomplete term deposit catalogue")
    matches = [p for p in products if isinstance(p, dict) and p.get("name") == name]
    if len(matches) != 1:
        raise ValueError(f"Unable to identify a unique current {name}")
    item = matches[0]
    key = item["productId"]
    if (not re.fullmatch(r"[a-zA-Z0-9_-]+", key)
            or sum(isinstance(p, dict) and p.get("productId") == key for p in products) != 1
            or item["brand"] != brand or item["productCategory"] != "TERM_DEPOSITS"
            or item["isTailored"] is not False):
        raise ValueError("Unverified product identity or tailored deposit")
    if (timestamp(item["lastUpdated"]) > now
            or "effectiveFrom" in item and timestamp(item["effectiveFrom"]) > now
            or "effectiveTo" in item and timestamp(item["effectiveTo"]) <= now):
        raise ValueError("Future or expired product")
    return item


def positive_months(value):
    return re.fullmatch(r"P[1-9][0-9]*M", value)


def amount(value):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
        raise ValueError("Expected decimal string")
    return Decimal(value)


def check_rate(r, bank):
    if (r["depositRateType"] != "FIXED" or not positive_months(r["additionalValue"])
            or amount(r["rate"]) >= 1 or r["calculationFrequency"] != "P1D"):
        raise ValueError("Unverified fixed rate, term or calculation frequency")
    if r["applicationType"] == "PERIODIC":
        frequency = r["applicationFrequency"]
        if not positive_months(frequency) or int(frequency[1:-1]) > int(r["additionalValue"][1:-1]):
            raise ValueError("Invalid payment period")
    elif r["applicationType"] != "MATURITY" or r.get("applicationFrequency", r["additionalValue"]) != r["additionalValue"]:
        raise ValueError("Unverified payment terms")
    tiers = r.get("tiers", [])
    if not isinstance(tiers, list) or (bank == "bankwest" and len(tiers) != 2):
        raise ValueError("Unverified tiers")
    units = set()
    for tier in tiers:
        unit = tier["unitOfMeasure"]
        low = amount(tier["minimumValue"])
        if unit in units or unit not in ("DOLLAR", "MONTH") or amount(tier["maximumValue"]) < low:
            raise ValueError("Invalid tier unit or range")
        units.add(unit)
        if unit == "MONTH" and low != Decimal(r["additionalValue"][1:-1]):
            raise ValueError("Inconsistent term")
        if unit == "DOLLAR" and tier["rateApplicationMethod"] != "WHOLE_BALANCE":
            raise ValueError("Unverified balance method")


def rate_conditions(row):
    # Keep every disclosed condition, independent of object and tier order.
    conditions = {k: v for k, v in row.items() if k != "rate"}
    # check_rate accepts an omitted frequency at maturity or the term itself.
    if row["applicationType"] == "MATURITY":
        conditions.pop("applicationFrequency", None)
    # Decimal equality ignores padding without rounding or rewriting source rows.
    bounds = []
    if "tiers" in conditions:
        conditions["tiers"] = []
        for tier in sorted(row["tiers"], key=lambda t: t["unitOfMeasure"]):
            details = tier.copy()
            bounds.append((amount(details.pop("minimumValue")), amount(details.pop("maximumValue"))))
            conditions["tiers"].append(details)
    return json.dumps(conditions, sort_keys=True), tuple(bounds)


def rates(item, listed, bank, months):
    for key in ("brand", "name", "productId", "productCategory", "isTailored",
                "lastUpdated", "effectiveFrom", "effectiveTo"):
        if item.get(key) != listed.get(key):
            raise ValueError(f"Catalogue and detail disagree on {key}")
    for field, key in (("constraints", "constraintType"), ("eligibility", "eligibilityType"),
                       ("features", "featureType")):
        values = item[field]
        if not isinstance(values, list) or not values or not all(v[key] for v in values):
            raise ValueError(f"Missing product {field}")
    if not any(c["constraintType"] in ("MIN_BALANCE", "OPENING_BALANCE") and amount(c["additionalValue"]) > 0
               for c in item["constraints"]):
        raise ValueError("Missing minimum deposit")
    records = item["depositRates"]
    if not isinstance(records, list) or not records:
        raise ValueError("No published rate rows")
    candidates, values, skipped = [], {}, []
    for pos, r in enumerate(records, 1):
        try:
            check_rate(r, bank)
            key = rate_conditions(r)
            values.setdefault(key, set()).add(Decimal(r["rate"]))
            candidates.append((pos, r, key))
        except (KeyError, ValueError, TypeError, AttributeError) as exc:
            skipped.append(dict(position=pos, reason=str(exc)))
    results = []
    for pos, r, key in candidates:
        if len(values[key]) > 1:
            skipped.append(dict(position=pos, reason="Conflicting rates for identical conditions"))
        elif months is None or r["additionalValue"] == f"P{months}M":
            results.append(r)
    skipped.sort(key=lambda s: s["position"])
    for entry in skipped:
        row = records[entry["position"] - 1]
        if isinstance(row, dict):
            entry["name"] = " ".join(row[k] for k in ("additionalValue", "applicationType", "applicationFrequency")
                                     if isinstance(row.get(k), str)) or "Unknown term"
        else:
            entry["name"] = "Unreadable rate"
    if not results:
        if skipped:
            raise ValueError(f"No verifiable matching term. Skipped rows {skipped}")
        raise Invalid("No matching fixed term. Omit --months for all published terms.")
    return results, skipped


def check_url(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    params = parse_qs(actual.query, keep_blank_values=True)
    # Bankwest explicitly includes the default first page in its catalogue link.
    if expected.query and params.get("page") == ["1"]:
        del params["page"]
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or params != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Unexpected product URL or parameters")


def fetch(url, host, version):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={host}, headers={"x-v": str(version)},
                                        timeout=18, max_bytes=2_000_000, accept="application/json,*/*", expect_json=True)
    check_url(url, final)
    page = json.loads(raw.decode("utf-8"))
    if page.get("errors"):
        raise ValueError("Bank returned product errors")
    links = page.get("links", {})
    if links.get("next") or links.get("prev"):
        raise ValueError("Incomplete bank response")
    for key in ("self", "first", "last"):
        if key in links:
            check_url(url, links[key])
    return page


def empty_catalogue(page):
    return (set(page) == {"data", "meta", "links"} and page["data"] == {"products": []}
            and set(page["links"]) == {"self"} and isinstance(page["links"]["self"], str)
            and page["meta"] == {"totalRecords": 0, "totalPages": 0}
            and all(type(value) is int for value in page["meta"].values()))


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("bank", type=bank_key, choices=BANKS)
    parser.add_argument("--months", type=int, help="exact number of months, omit for all terms")
    parser.add_argument("--json", action="store_true", help="compact JSON")
    url = "https://open-api.bankwest.com.au/bwpublic/cds-au/v1/banking/products"
    owner = "Australian bank product reference data"
    try:
        args = parser.parse_args(argv)
        host, brand, owner = BANKS[args.bank]
        base = f"https://{host}" + ("/bwpublic" if args.bank == "bankwest" else "") + "/cds-au/v1/banking/products"
        url = base + QUERY
        if args.months is not None and args.months <= 0:
            raise Invalid("Use positive whole months")
        page = fetch(url, host, 5)
        if empty_catalogue(page):
            meta = provenance(url, owner, licence=RIGHTS)
            meta.update(catalogue_url=url, latest_data=None, notice=NOTICE, product=None,
                        warnings=["No current term deposits listed. Product availability and rates unknown."],
                        total=0, returned=0, paging_complete=True, partial=False, skipped=[], skipped_count=0)
            return result_envelope([], meta)
        now = now or datetime.now(timezone.utc)
        listed = select(page, owner, brand, now)
        url = base + "/" + listed["productId"]
        item = fetch(url, host, 7)["data"]
        results, skipped = rates(item, listed, args.bank, args.months)
        warnings = []
        if now - timestamp(item["lastUpdated"]) > timedelta(days=90):
            warnings.append("Product update over 90 days old. Confirm rates with the bank.")
        meta = provenance(url, owner, licence=RIGHTS, latest_data=item["lastUpdated"])
        meta.update(catalogue_url=base + QUERY, notice=NOTICE, warnings=warnings,
                    product={k: v for k, v in item.items() if k != "depositRates"},
                    total=len(item["depositRates"]), returned=len(results), paging_complete=True,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, owner), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Unverified deposit data: {exc}", provenance(url, owner))


if __name__ == "__main__":
    data = lookup(sys.argv[1:])
    print(json.dumps(data, ensure_ascii=False, indent=None if "--json" in sys.argv else 2))
    sys.exit(data.get("error", {}).get("code", 0))
