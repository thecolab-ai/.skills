#!/usr/bin/env python3
"""Read current Westpac Australia Open Banking product reference data."""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "digital-api.westpac.com.au"
BASE = "https://digital-api.westpac.com.au/cds-au/v1/banking/products"
INDEX = BASE + "?effective=CURRENT&page=1&page-size=100"
OWNER = "Westpac Banking Corporation"
TERMS = "Westpac Product API https://www.westpac.com.au/about-westpac/innovation/open-banking/product-api/"
CAUTION = ("Check westpac.com.au for current terms. Last update is per product. "
           "Missing rates, fees or conditions are unknown. Rates are decimal fractions, "
           "amounts in AUD unless specified. Keep conditions with each rate.")
FIELDS = ("productId", "name", "brand", "productCategory", "lastUpdated", "isTailored")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url, version):
    reply = nzfetch.fetch_json(url, headers={"x-v": version}, accept="application/json",
                               browser_headers=False, timeout=15, max_bytes=3_000_000,
                               allowed_hosts={HOST})
    if reply.get("errors") or reply["links"]["self"] != url:
        raise ValueError("Unexpected product response or page")
    return reply


def timestamp(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Missing time zone in product timestamp")
    return stamp


def parse_index(reply, now):
    products = reply["data"]["products"]
    meta = reply["meta"]
    total = meta["totalRecords"]
    if (type(total) is not int or not isinstance(products, list) or not 1 <= total <= 100
            or len(products) != total or meta["totalPages"] != 1 or reply["links"].get("next")):
        raise ValueError("Incomplete Westpac list or more than one page")
    index = {}
    for product in products:
        row = {k: product[k] for k in FIELDS}
        pid = row["productId"]
        if (not re.fullmatch(r"[a-zA-Z0-9_-]+", pid) or pid in index or row["brand"] != "Westpac"
                or type(row["isTailored"]) is not bool
                or not all(isinstance(row[k], str) and row[k].strip() for k in ("name", "productCategory"))):
            raise ValueError("Unexpected, missing or duplicate Westpac product")
        if timestamp(row["lastUpdated"]) > now:
            raise ValueError("Future product update")
        for field in ("effectiveFrom", "effectiveTo"):
            if field in product:
                row[field] = product[field]
                bound = timestamp(row[field])
                if (field == "effectiveFrom" and bound > now) or (field == "effectiveTo" and bound < now):
                    raise ValueError("Product outside effective dates")
        index[pid] = row
    if (now - max(timestamp(r["lastUpdated"]) for r in index.values())).days > 90:
        raise ValueError("Stale product list, no updates in 90 days")
    return index


def parse_detail(reply, summary):
    data = reply["data"]
    if any(data[k] != value for k, value in summary.items()):
        raise ValueError("Product detail differs from current listing")
    # Keep whole objects so rates cannot be separated from their qualifiers.
    sections = {"depositRates": "depositRateType", "lendingRates": "lendingRateType",
                "fees": "feeType", "eligibility": "eligibilityType"}
    if not any(data.get(k) for k in ("depositRates", "lendingRates", "fees")):
        raise ValueError("No verifiable rates or fees in product detail")
    for section, key in sections.items():
        items = data.get(section, [])
        if not isinstance(items, list):
            raise ValueError(f"Invalid {section}")
        for item in items:
            if not isinstance(item[key], str) or not item[key]:
                raise ValueError(f"Missing {key}")
            if section.endswith("Rates"):
                for rate in ("rate", "comparisonRate"):
                    if rate in item or rate == "rate":
                        if not re.fullmatch(r"-?\d+(?:\.\d+)?", item[rate]):
                            raise ValueError(f"Invalid {rate}")
                for array, required in (("tiers", "unitOfMeasure"), ("applicabilityConditions", "rateApplicabilityType")):
                    values = item.get(array, [])
                    if not isinstance(values, list) or any(not v[required] for v in values):
                        raise ValueError(f"Invalid rate {array}")
            if section == "fees":
                method = item["feeMethodUType"]
                amount = item[method]
                # Some variable fees have no quoted amount or explanation.
                if (not isinstance(item["name"], str) or not item["name"].strip()
                        or not isinstance(amount, dict) or (not amount and method != "variable")):
                    raise ValueError("Incomplete fee")
    return data


def lookup(argv):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="current product IDs and categories")
    listing.add_argument("--match", help="substring of name, category or ID")
    detail = commands.add_parser("detail", help="full public product record")
    detail.add_argument("product_id", help="exact ID from list")
    for command in (listing, detail):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        term = getattr(args, "match", None)
        if term is not None and not term.strip():
            raise InputError("Supply a non-empty --match")
        index = parse_index(fetch(url, "5"), datetime.now(timezone.utc))
        if args.command == "detail":
            if args.product_id not in index:
                raise InputError("Unknown current Westpac product ID. Check list.")
            url = BASE + "/" + args.product_id
            rows = [parse_detail(fetch(url, "7"), index[args.product_id])]
        else:
            needle = (term or "").strip().casefold()
            rows = [row for row in index.values() if any(needle in row[k].casefold()
                    for k in ("productId", "name", "productCategory"))]
            if not rows:
                raise InputError("No matching current Westpac product")
        latest = max((r["lastUpdated"] for r in rows), key=timestamp)
        meta = provenance(url, OWNER, licence=TERMS, latest_data=latest)
        meta.update(total=len(rows), catalogue_total=len(index), complete=True, catalogue_url=INDEX, note=CAUTION)
        return result_envelope(rows, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.UnexpectedReply:
        code, message = 6, "Invalid JSON from Westpac"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        code, message = 6, f"Cannot verify Westpac data: {exc}"
    return error_envelope(code, message, provenance(url, OWNER, licence=TERMS))


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
        if "retry_after" in error:
            print("Retry-After", error["retry_after"], file=sys.stderr)
    else:
        info = result["meta"]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**info))
        print("All {total} matches in {catalogue_total} products. {note}".format(**info))
        for row in result["results"]:
            print("{productId} | {name} | {productCategory} | updated {lastUpdated}".format(**row))
            if row["isTailored"]:
                print("  Tailored product")
            if argv[0] == "detail":
                for field, value in row.items():
                    if field not in FIELDS:
                        print(field, json.dumps(value, indent=2, ensure_ascii=False))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
