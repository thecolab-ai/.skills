#!/usr/bin/env python3
"""Read Bankwest residential loan rates by product, purpose and repayment type."""
import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import html
import json
import unicodedata
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "open-api.bankwest.com.au"
BASE = "https://" + HOST + "/bwpublic/cds-au/v1/banking/products"
URL = BASE + "?effective=CURRENT&product-category=RESIDENTIAL_MORTGAGES&page-size=100"
PRODUCTS = {"simple": "Bankwest Simple Home Loan", "variable-package": "Complete Variable Home Loan Package",
            "fixed": "Fixed Rate Home Loan", "fixed-package": "Complete Fixed Home Loan Package"}
PURPOSE = {"owner": "OWNER_OCCUPIED", "investor": "INVESTMENT"}
REPAYMENT = {"principal": "PRINCIPAL_AND_INTEREST", "interest-only": "INTEREST_ONLY"}
NOTICE = ("Annual rates, comparison rates and LVR bounds are decimal fractions. Amounts in AUD. "
          "Keep tier applicability conditions with each rate. Scheme offers have separate eligibility. "
          "Comparison rates assume $150,000 over 25 years. Other amounts or terms can change them. "
          "Some costs and savings are excluded. Missing fees unknown. No individual quote.")
RIGHTS = "Public CDR product data. General redistribution rights unconfirmed."


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def option(value):
    return plain(value).replace(" ", "-")


def rate_name(row, pos):
    if isinstance(row, dict):
        parts = [row.get(k) for k in ("loanPurpose", "repaymentType", "additionalValue")]
        label = " ".join(p.strip() for p in parts if isinstance(p, str) and p.strip())
        if label:
            return label
    return f"Rate {pos}"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def timestamp(value):
    # fromisoformat normalises out-of-range offset minutes instead of rejecting them.
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                        r"(?:[.][0-9]+)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value):
        raise ValueError("Invalid product timestamp or timezone offset")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def select(page, name, brand, now):
    products, meta = page["data"]["products"], page["meta"]
    links = page["links"]
    check_url(URL, links["self"])
    if (not isinstance(products, list) or type(meta["totalRecords"]) is not int
            or type(meta["totalPages"]) is not int or meta["totalRecords"] != len(products)
            or meta["totalPages"] != (1 if products else 0) or "next" in links or "prev" in links
            or "errors" in page or "error" in page):
        raise ValueError("Incomplete or inconsistent product catalogue")
    if not products:
        if (set(links) != {"self"} or set(page) != {"data", "meta", "links"}
                or set(page["data"]) != {"products"} or set(meta) != {"totalRecords", "totalPages"}):
            raise ValueError("Unexpected empty product catalogue")
        return None
    matches = [p for p in products if isinstance(p, dict) and plain(p.get("name")) == plain(name)]
    if len(matches) != 1:
        raise ValueError(f"Unable to identify a unique current {name}")
    item = matches[0]
    key = item["productId"]
    if (not re.fullmatch(r"[a-zA-Z0-9_-]+", key)
            or sum(isinstance(p, dict) and p.get("productId") == key for p in products) != 1
            or item["brand"] != brand or item["productCategory"] != "RESIDENTIAL_MORTGAGES"
            or item["isTailored"] is not False):
        raise ValueError("Unverified product identity or tailored loan")
    if (timestamp(item["lastUpdated"]) > now
            or "effectiveFrom" in item and timestamp(item["effectiveFrom"]) > now
            or "effectiveTo" in item and timestamp(item["effectiveTo"]) <= now):
        raise ValueError("Future or expired product")
    return item


def amount(value):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
        raise ValueError("Expected decimal string")
    return Decimal(value)


def conditions(obj):
    if "applicabilityConditions" not in obj:
        return ()
    rules = obj["applicabilityConditions"]
    if not isinstance(rules, list) or not rules:
        raise ValueError("Missing pricing conditions")
    for rule in rules:
        if not rule["rateApplicabilityType"] or (rule["rateApplicabilityType"] == "OTHER"
                                                and not rule["additionalInfo"].strip()):
            raise ValueError("Incomplete pricing condition")

    def key(rule):
        if "additionalInfo" in rule:
            rule = dict(rule, additionalInfo=plain(rule["additionalInfo"]))
        return json.dumps(rule, sort_keys=True)

    return tuple(sorted(key(rule) for rule in rules))


def rate_key(row, fixed):
    if (row["lendingRateType"] != ("FIXED" if fixed else "VARIABLE")
            or row["loanPurpose"] not in PURPOSE.values() or row["repaymentType"] not in REPAYMENT.values()
            or row["calculationFrequency"] != "P1D" or row["applicationFrequency"] != "P1M"
            or row["applicationType"] != "PERIODIC" or row["interestPaymentDue"] != "IN_ARREARS"
            or "\ufffd" in json.dumps(row, ensure_ascii=False)):
        raise ValueError("Unverified rate type, purpose or payment basis")
    term = row.get("additionalValue")
    if fixed and not re.fullmatch(r"P[1-9][0-9]*M", term) or not fixed and term is not None:
        raise ValueError("Unexpected fixed period")
    tiers = {}
    for tier in row["tiers"]:
        unit = tier["unitOfMeasure"]
        low, high = amount(tier["minimumValue"]), amount(tier["maximumValue"])
        if unit in tiers or high < low:
            raise ValueError("Repeated or reversed tier")
        if unit == "PERCENT":
            if (tier["name"] != "LVR" or high > 1 or high == 0
                    or tier["rateApplicationMethod"] != "WHOLE_BALANCE"):
                raise ValueError("Unverified LVR")
        elif unit != "MONTH" or not fixed or low != high or low != Decimal(term[1:-1]):
            raise ValueError("Inconsistent term tier")
        tiers[unit] = (low, high, conditions(tier))
    if "PERCENT" not in tiers or fixed and "MONTH" not in tiers:
        raise ValueError("Incomplete rate tiers")
    return row["loanPurpose"], row["repaymentType"], term, conditions(row), tuple(sorted(tiers.items()))


def rates(item, args):
    records = item["lendingRates"]
    if not isinstance(records, list) or not records:
        raise ValueError("No lending rates")
    candidates, values, skipped = [], {}, []
    for pos, row in enumerate(records, 1):
        try:
            key = rate_key(row, args.product.startswith("fixed"))
            pair = amount(row["rate"]), amount(row["comparisonRate"])
            if max(pair) >= 1:
                raise ValueError("Unexpected annual fraction")
            values.setdefault(key, set()).add(pair)
            candidates.append((pos, row, key))
        except (KeyError, ValueError, TypeError, AttributeError) as exc:
            skipped.append(dict(kind="rate", name=rate_name(row, pos), position=pos,
                                reason=str(exc)))
    selected = []
    for pos, row, key in candidates:
        if len(values[key]) > 1:
            skipped.append(dict(kind="rate", name=rate_name(row, pos), position=pos,
                                reason="Conflicting rates for identical terms"))
        elif ((not args.purpose or row["loanPurpose"] == PURPOSE[args.purpose])
              and (not args.repayment or row["repaymentType"] == REPAYMENT[args.repayment])
              and (not args.months or row["additionalValue"] == f"P{args.months}M")):
            selected.append(row)
    return selected, sorted(skipped, key=lambda x: x["position"])


def check_conditions(info, skipped):
    for field, kind in (("constraints", "constraint"), ("eligibility", "eligibility"), ("features", "feature")):
        if field not in info:
            continue
        if not isinstance(info[field], list):
            raise ValueError(f"Invalid {field}")
        valid = []
        for pos, entry in enumerate(info[field], 1):
            label = entry.get(kind + "Type") if isinstance(entry, dict) else None
            if (isinstance(label, str) and label.strip() and "\ufffd" not in json.dumps(entry, ensure_ascii=False)
                    and isinstance(entry.get("additionalValue", ""), str)
                    and isinstance(entry.get("additionalInfo", ""), str)
                    and (label != "OTHER" or entry.get("additionalInfo", "").strip()
                         or entry.get("additionalValue", "").strip())):
                valid.append(entry)
            else:
                name = label if isinstance(label, str) and label.strip() else f"{kind} {pos}"
                skipped.append(dict(kind=kind, name=name, position=pos, reason="Unreadable product condition"))
        info[field] = valid
    minimum, = [c for c in info["constraints"] if c["constraintType"] == "MIN_LIMIT"]
    if amount(minimum["additionalValue"]) <= 0 or not info["eligibility"]:
        raise ValueError("Missing or invalid loan minimum or eligibility")


def product(item, listed, skipped=None, warnings=None):
    for key in ("brand", "name", "productId", "productCategory", "isTailored",
                "lastUpdated", "effectiveFrom", "effectiveTo"):
        if item.get(key) != listed.get(key):
            raise ValueError(f"Catalogue and detail disagree on {key}")
    info = {k: item[k] for k in ("name", "productId", "additionalInformation", "fees", "constraints", "eligibility")}
    if not all(isinstance(info[k], list) and info[k] for k in ("fees", "constraints", "eligibility")):
        raise ValueError("Missing product conditions")
    if skipped is None:
        skipped = []
    if warnings is None:
        warnings = []
    info["fees"] = verified_fees(info["fees"], "package" in plain(info["name"]), skipped, warnings)
    if "features" in item:
        info["features"] = item["features"]
    check_conditions(info, skipped)
    return info


def check_fee(fee, package):
    method = fee["feeMethodUType"]
    if (not fee["name"].strip() or fee["currency"] != "AUD" or not isinstance(fee[method], dict)
            or "\ufffd" in json.dumps(fee, ensure_ascii=False)):
        raise ValueError("Unexpected fee")
    if method == "fixedAmount":
        amount(fee[method]["amount"])
    elif method == "rateBased":
        if amount(fee[method]["rate"]) >= 1:
            raise ValueError("Invalid fee rate")
        for limit in fee[method].get("amountRange", {}).values():
            amount(limit)
    elif method != "variable" or not fee["additionalInfo"].strip():
        raise ValueError("Unverified fee method")
    if package:
        annual = fee.get("additionalValue") == "P1Y"
        if "additionalValue" not in fee:
            # Only the variable package uses prose for the period. "Semi-annually" is different.
            annual = re.match(r"^(?:(?:the )?fee is )?(?:(?:paid|payable) )?annually\b",
                              plain(fee["additionalInfo"]))
        if method != "fixedAmount" or fee["feeType"] != "PERIODIC" or not annual:
            raise ValueError("Unverified annual package fee")


def check_discounts(fee):
    discounts = fee["discounts"]
    if not isinstance(discounts, list) or "\ufffd" in json.dumps(discounts, ensure_ascii=False):
        raise ValueError("Unreadable discounts")
    exceeds_fee = False
    for discount in discounts:
        if discount["discountMethodUType"] != "fixedAmount":
            raise ValueError("Unverified discount method")
        reduction = amount(discount["fixedAmount"]["amount"])
        if fee["feeMethodUType"] == "fixedAmount" and reduction > amount(fee["fixedAmount"]["amount"]):
            exceeds_fee = True
    return exceeds_fee


def verified_fees(records, packaged, skipped, warnings):
    package_name = "Complete Home Loan Package Fee"
    package_rows = [pos for pos, fee in enumerate(records, 1)
                    if isinstance(fee, dict) and plain(fee.get("name")) == plain(package_name)]
    if packaged and not package_rows:
        skipped.append(dict(kind="fee", position=None, name=package_name, reason="Missing package fee"))
    valid = []
    for pos, fee in enumerate(records, 1):
        try:
            if pos in package_rows and len(package_rows) > 1:
                raise ValueError("Duplicate package fee")
            base = {k: v for k, v in fee.items() if k != "discounts"}
            check_fee(base, pos in package_rows)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            name = fee.get("name") if isinstance(fee, dict) else None
            if not isinstance(name, str) or not name.strip():
                name = f"Fee {pos}"
            skipped.append(dict(kind="fee", position=pos, name=name, reason=str(exc)))
            continue
        if "discounts" in fee:
            try:
                if check_discounts(fee):
                    warnings.append(f"{fee['name']}: listed discount exceeds the displayed fee. "
                                    "The fee may already include the reduction. Do not subtract it again.")
            except (KeyError, TypeError, ValueError) as exc:
                skipped.append(dict(kind="discount", position=pos, name=fee["name"], reason=str(exc)))
                warnings.append(f"{fee['name']}: discounts unknown. Do not adjust the displayed fee.")
                fee = base
        valid.append(fee)
    if len(valid) != len(records) or packaged and not package_rows:
        warnings.append("Fee data incomplete. Skipped charges and discounts are unknown.")
    return valid


def check_url(url, final):
    requested, actual = urlsplit(url), urlsplit(final)
    params = parse_qs(actual.query, keep_blank_values=True)
    if url == URL and params.get("page") == ["1"]:
        del params["page"]
    if (actual.scheme != "https" or actual.netloc.lower() != HOST
            or actual.path.rstrip("/") != requested.path.rstrip("/")
            or params != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Unexpected product or catalogue URL")


def fetch(url, version):
    body, _, final = nzfetch.fetch_bytes(
        url, accept="application/json,*/*", expect_json=True,
        allowed_hosts={HOST}, headers={"x-v": str(version)}, timeout=15, max_bytes=2_000_000)
    check_url(url, final)
    return json.loads(body.decode("utf-8"))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("product", type=option, choices=PRODUCTS)
    parser.add_argument("--purpose", type=option, choices=PURPOSE)
    parser.add_argument("--repayment", type=option, choices=REPAYMENT)
    parser.add_argument("--months", type=int, help="exact fixed period in months")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.months is not None and (args.months <= 0 or not args.product.startswith("fixed")):
            raise Invalid("Use positive months with fixed or fixed-package")
        page = fetch(url, 5)
        now = datetime.now(timezone.utc)
        listed = select(page, PRODUCTS[args.product], "Bankwest", now)
        if listed is None:
            meta = provenance(url, "Bankwest", licence=RIGHTS, latest_data=None)
            meta.update(catalogue_url=URL, product=None, total=0, returned=0, paging_complete=True,
                        partial=False, skipped=[], skipped_count=0, warnings=[],
                        notice="No home loans listed. Rates and availability unknown.")
            return result_envelope([], meta)
        url = BASE + "/" + listed["productId"]
        detail = fetch(url, 7)
        if "error" in detail or "errors" in detail:
            raise ValueError("Product detail contains an error")
        if "links" in detail:
            check_url(url, detail["links"]["self"])
        if ({"next", "prev"}.intersection(detail.get("links", {}))
                or detail.get("meta", {}).get("totalPages", 1) != 1):
            raise ValueError("Unexpected pagination in product detail")
        item = detail["data"]
        rows, skipped = rates(item, args)
        warnings = []
        info = product(item, listed, skipped, warnings)
        if any(issue["kind"] in ("eligibility", "constraint", "feature") for issue in skipped):
            warnings.append("Incomplete product conditions. Do not infer eligibility or limits.")
        if any(f["featureType"] == "OFFSET" for f in info.get("features", [])):
            warnings.append("Offset terms and fees may be incomplete in this feed. Check the offset percentage "
                            "and account charges on the product page before quoting. See additionalInformation.overviewUri.")
        if now - timestamp(item["lastUpdated"]) > timedelta(days=90):
            warnings.append("Product update over 90 days old. Confirm rates with Bankwest.")
        meta = provenance(url, "Bankwest", licence=RIGHTS, latest_data=item["lastUpdated"])
        meta.update(catalogue_url=URL, product=info, notice=NOTICE, warnings=warnings,
                    total=len(item["lendingRates"]), returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        if not rows:
            if any(issue["kind"] == "rate" for issue in skipped):
                return error_envelope(6, "No verified match in incomplete rates", meta)
            return error_envelope(2, "No matching rate in this product", meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, "Bankwest", licence=RIGHTS),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        code, message = 6, f"Cannot verify home loan data: {exc}"
    return error_envelope(code, message, provenance(url, "Bankwest", licence=RIGHTS))


if __name__ == "__main__":
    data = lookup(sys.argv[1:])
    print(json.dumps(data, ensure_ascii=False, indent=None if "--json" in sys.argv else 2))
    sys.exit(data.get("error", {}).get("code", 0))
