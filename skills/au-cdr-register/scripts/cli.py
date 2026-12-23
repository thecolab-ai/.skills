#!/usr/bin/env python3
"""Search Australian CDR holder brands or recipient entities and their software."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Australian Competition and Consumer Commission"
HOST = "api.cdr.gov.au"
BASE = f"https://{HOST}/cdr-register/v1/all/"
ENDPOINTS = {"holders": (BASE + "data-holders/brands/summary", 2),
             "recipients": (BASE + "data-recipients", 4)}
INDUSTRIES = ("banking", "energy", "non-bank-lending")
NOTICES = {
    "holders": "Brand summary only. Operational status and consumer sharing availability unknown. "
               "Missing productBaseUri means no separate address reported. No provider URLs tested.",
    "recipients": "Includes former recipients and removed software. Check each published status. "
                  "All brands and products under each matching entity are shown. No endorsement implied.",
}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def fields(item, names):
    result = {}
    for key in names:
        if not isinstance(item[key], str) or not item[key].strip():
            raise ValueError(f"Invalid {key}")
        result[key] = item[key]
    return result


def unique(items, key):
    if not isinstance(items, list):
        raise ValueError("Invalid register list")
    seen = set()
    for item in items:
        if not isinstance(item, dict) or not isinstance(item[key], str) or item[key] in seen:
            raise ValueError(f"Invalid or duplicate {key}")
        seen.add(item[key])
    return items


def holder(item):
    result = fields(item, ("brandName", "publicBaseUri", "lastUpdated"))
    for key in ("dataHolderBrandId", "interimId", "brandGroup", "productBaseUri", "abn", "acn"):
        if key in item:
            result.update(fields(item, (key,)))
    if not result.get("dataHolderBrandId") and not result.get("interimId"):
        raise ValueError("Missing holder identifiers")
    for key in ("publicBaseUri", "productBaseUri"):
        if key in result:
            parts = urlsplit(result[key])
            if parts.scheme != "https" or not parts.hostname or parts.username is not None:
                raise ValueError("Invalid provider address")
    industries = item["industries"]
    if not isinstance(industries, list) or not industries or any(i not in INDUSTRIES for i in industries):
        raise ValueError("Unexpected industries")
    result["industries"] = industries
    return result


def recipient(item):
    result = fields(item, ("legalEntityId", "legalEntityName", "accreditationNumber",
                           "accreditationLevel", "status", "lastUpdated"))
    result["dataRecipientBrands"] = []
    for brand in unique(item["dataRecipientBrands"], "dataRecipientBrandId"):
        record = fields(brand, ("dataRecipientBrandId", "brandName", "status"))
        record["softwareProducts"] = [
            fields(product, ("softwareProductId", "softwareProductName", "status"))
            for product in unique(brand["softwareProducts"], "softwareProductId")
        ]
        result["dataRecipientBrands"].append(record)
    return result


def matches(row, query):
    values = [row.get(k, "") for k in ("brandName", "brandGroup", "abn", "acn",
                                       "legalEntityName", "accreditationNumber")]
    for brand in row.get("dataRecipientBrands", []):
        values.append(brand["brandName"])
        values.extend(p["softwareProductName"] for p in brand["softwareProducts"])
    return any(query in value.casefold() for value in values)


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt > datetime.now(timezone.utc):
        raise ValueError("Invalid update time")
    return dt


def parse(reply, role):
    if (not isinstance(reply, dict) or reply.get("errors") or reply["meta"] != {}
            or reply["links"] != {"self": ENDPOINTS[role][0]}
            or not isinstance(reply["data"], list) or not reply["data"]):
        raise ValueError("Empty, paginated or unexpected register response")
    rows, seen = [], set()
    for item in reply["data"]:
        row = holder(item) if role == "holders" else recipient(item)
        timestamp(row["lastUpdated"])
        for key in ("dataHolderBrandId", "interimId", "legalEntityId"):
            if key in row:
                if (key, row[key]) in seen:
                    raise ValueError("Duplicate register identifier")
                seen.add((key, row[key]))
        rows.append(row)
    return rows


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("role", choices=ENDPOINTS)
    parser.add_argument("query", nargs="?", help="partial name, ABN, ACN or accreditation number")
    parser.add_argument("--industry", choices=INDUSTRIES, help="holders only")
    parser.add_argument("--json", action="store_true", help="compact JSON")
    url = ENDPOINTS["holders"][0]

    def fail(code, message, retry=None):
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
        return code

    try:
        args = parser.parse_args(argv)
        url, version = ENDPOINTS[args.role]
        if args.query is not None and not args.query.strip():
            return fail(2, "Empty query")
        if args.role == "recipients" and args.industry:
            return fail(2, "Industry is only available for holders")
    except ValueError as exc:
        return fail(2, str(exc))

    try:
        reply = nzfetch.fetch_json(url, timeout=12, max_bytes=4_000_000, headers={"x-v": str(version)},
                                   accept="application/json", allowed_hosts=[HOST])
        rows = parse(reply, args.role)
    except nzfetch.FetchError as exc:
        return fail(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return fail(6, f"Invalid CDR register: {exc}")

    query = (args.query or "").strip().casefold()
    found = [row for row in rows if (not args.industry or args.industry in row["industries"])
             and matches(row, query)]
    if not found:
        return fail(2, "No register match. Check role, spelling or industry. Coverage unknown.")
    meta = provenance(url, OWNER, latest_data=max((row["lastUpdated"] for row in found), key=timestamp))
    meta.update(source_count=len(rows), returned=len(found), paging="one unpaged list, no source total",
                unit="holder brands" if args.role == "holders" else "recipient legal entities",
                notice=NOTICES[args.role], freshness="unknown, lastUpdated is a record change timestamp")
    print(json.dumps(result_envelope(found, meta), indent=None if args.json else 2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
