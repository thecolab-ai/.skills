#!/usr/bin/env python3
"""Read Bank Australia personal loan rates and their conditions."""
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

HOST = "public.cdr.bankaust.com.au"
BASE = "https://" + HOST + "/cds-au/v1/banking/products"
URL = BASE + "?effective=CURRENT&product-category=PERS_LOANS&page-size=100"
PRODUCTS = {"car": "Fixed Car Loan", "lifestyle": "Lifestyle Personal Loan",
            "clean-energy": "Clean Energy Personal Loan"}
NOTICE = ("Annual rates and comparison rates are decimal fractions. Amounts in AUD. "
          "Comparison rates apply only to the example and may exclude fees. "
          "Other terms or amounts can change them. Missing fees unknown. No individual quote. ")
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
        parts = [row.get(k) for k in ("additionalInfo", "lendingRateType")]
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
            or item["brand"] != brand or item["productCategory"] != "PERS_LOANS"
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


def rate_key(row, car):
    if (row["lendingRateType"] != ("FIXED" if car else "VARIABLE")
            or row["loanPurpose"] != "OTHER" or row["repaymentType"] != "PRINCIPAL_AND_INTEREST"
            or row["calculationFrequency"] != "P1D" or row["applicationFrequency"] != "P1M"
            or row["applicationType"] != "PERIODIC" or row["interestPaymentDue"] != "IN_ARREARS"
            or "tiers" in row or "applicabilityConditions" in row
            or "\ufffd" in json.dumps(row, ensure_ascii=False)):
        raise ValueError("Unverified rate type, purpose or payment basis")
    term = row.get("additionalValue")
    if not isinstance(row.get("additionalInfo", ""), str):
        raise ValueError("Invalid rate condition")
    condition = plain(row.get("additionalInfo"))
    if car:
        if not re.fullmatch(r"P[1-9][0-9]*[YM]", term) or "vehicle" not in condition:
            raise ValueError("Missing vehicle condition or fixed period")
    elif term is not None:
        raise ValueError("Unexpected term on variable rate")
    return term, condition


def rates(item, args):
    records = item["lendingRates"]
    if not isinstance(records, list) or not records:
        raise ValueError("No lending rates")
    candidates, values, skipped = [], {}, []
    for pos, row in enumerate(records, 1):
        try:
            key = rate_key(row, args.product == "car")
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
        else:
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
                         or entry.get("additionalValue", "").strip())
                    and (kind != "eligibility" or entry.get("additionalInfo", "").strip())):
                valid.append(entry)
            else:
                name = label if isinstance(label, str) and label.strip() else f"{kind} {pos}"
                skipped.append(dict(kind=kind, name=name, position=pos, reason="Unreadable product condition"))
        info[field] = valid
    minimum, = [c for c in info["constraints"] if c["constraintType"] == "MIN_LIMIT"]
    if amount(minimum["additionalValue"]) <= 0 or not info["eligibility"]:
        raise ValueError("Missing or invalid loan minimum or eligibility")


def product(item, listed, skipped):
    for key in ("brand", "name", "productId", "productCategory", "isTailored",
                "lastUpdated", "effectiveFrom", "effectiveTo"):
        if item.get(key) != listed.get(key):
            raise ValueError(f"Catalogue and detail disagree on {key}")
    info = {k: item[k] for k in ("name", "productId", "additionalInformation", "constraints",
                                 "features", "eligibility", "description", "effectiveFrom")}
    if "effectiveTo" in item:
        info["effectiveTo"] = item["effectiveTo"]
    check_conditions(info, skipped)
    if "\ufffd" in json.dumps(info, ensure_ascii=False):
        raise ValueError("Missing or unreadable product conditions")
    return info


def check_fee(fee):
    if (not fee["feeType"].strip() or "\ufffd" in json.dumps(fee, ensure_ascii=False)
            or not isinstance(fee.get("discounts", []), list)):
        raise ValueError("Unreadable fee or waiver")
    if (not fee["name"].strip() or fee.get("currency", "AUD") != "AUD"
            or fee["feeMethodUType"] != "fixedAmount"):
        raise ValueError("Unexpected fee")
    charge = amount(fee["fixedAmount"]["amount"])
    for discount in fee.get("discounts", []):
        if (discount["discountMethodUType"] != "fixedAmount"
                or amount(discount["fixedAmount"]["amount"]) > charge
                or not discount["eligibility"]
                or not all(e["additionalInfo"].strip() for e in discount["eligibility"])):
            raise ValueError("Invalid waiver or missing condition")


def verified_fees(records):
    valid, skipped = [], []
    if not isinstance(records, list) or not records:
        return [], [dict(kind="fee", name="Fee schedule", amount=None, position=None,
                         reason="Missing fee schedule")]
    for pos, fee in enumerate(records, 1):
        try:
            check_fee(fee)
            valid.append(fee)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            name = fee.get("name") if isinstance(fee, dict) else None
            if not isinstance(name, str) or not name.strip() or "\ufffd" in name:
                name = f"Fee {pos}"
            skipped.append(dict(kind="fee", name=name, amount=None, position=pos, reason=str(exc)))
    if not any(isinstance(f, dict) and f.get("feeType") == "UPFRONT" for f in records):
        skipped.append(dict(kind="fee", name="Establishment fee", amount=None, position=None,
                            reason="Missing upfront fee"))
    return valid, skipped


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
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        page = fetch(url, 5)
        now = datetime.now(timezone.utc)
        listed = select(page, PRODUCTS[args.product], "Bank Australia", now)
        if listed is None:
            meta = provenance(url, "Bank Australia", licence=RIGHTS, latest_data=None)
            meta.update(catalogue_url=URL, product=None, total=0, returned=0, paging_complete=True,
                        partial=False, skipped=[], skipped_count=0, warnings=[],
                        notice="No personal loans listed. Rates and availability unknown.")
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
        if skipped:
            warnings.append("Some rate conditions or values could not be verified. See skipped.")
        rate_issues = len(skipped)
        info = product(item, listed, skipped)
        if len(skipped) > rate_issues:
            warnings.append("Incomplete product conditions. Do not infer eligibility or limits.")
        info["fees"], fee_issues = verified_fees(item.get("fees"))
        skipped.extend(fee_issues)
        if fee_issues:
            warnings.append("Fee data incomplete. Skipped charges and waivers are unknown.")
        if args.product == "car":
            example = "Secured $30,000 over five years."
            warnings.append("Used vehicle age and term unresolved. CDR eligibility and fixed period "
                            "conflict with the bank's Used Car Loan page. Do not infer either limit "
                            "from P7Y. See additionalInformation.eligibilityUri and rate conditions.")
            if any(rule["eligibilityType"] == "RESIDENCY_STATUS" and rule.get("additionalValue") == "AU"
                   for rule in info["eligibility"]):
                warnings.append("EV residency unresolved. The feed lists Australia. The bank's EV FAQ "
                                "also mentioned New Zealand citizens or permanent residents on 2026-12-27. "
                                "Do not infer eligibility. Check the Electric Vehicle Loan FAQ.")
        else:
            example = "Unsecured $10,000 over three years."
            if args.product == "clean-energy":
                warnings.append("Only eligible upgrades qualify. See additionalInformation.feesAndPricingUri.")
            else:
                warnings.append("CDR may list an EV waiver under Lifestyle. Applicability unconfirmed.")
        if now - timestamp(item["lastUpdated"]) > timedelta(days=90):
            warnings.append("Product update over 90 days old. Confirm rates with Bank Australia.")
        meta = provenance(url, "Bank Australia", licence=RIGHTS, latest_data=item["lastUpdated"])
        meta.update(catalogue_url=URL, product=info, notice=NOTICE + example, warnings=warnings,
                    total=len(item["lendingRates"]), returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        if not rows:
            return error_envelope(6, "No verified rates", meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, "Bank Australia", licence=RIGHTS),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        code, message = 6, f"Cannot verify personal loan data: {exc}"
    return error_envelope(code, message, provenance(url, "Bank Australia", licence=RIGHTS))


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False, indent=None if "--json" in argv else 2))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
