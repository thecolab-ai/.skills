#!/usr/bin/env python3
"""Read current Queensland water and quarry charges by product ID or description."""
from __future__ import annotations

import argparse
import time
import html
import unicodedata
import csv
import hashlib
import io
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

from provenance import error_envelope, provenance, result_envelope

HOST = "https://www.data.qld.gov.au"
SOURCE_URL = HOST + "/dataset/rdmw-fees-external-publishing"
API = HOST + "/api/3/action/package_show?id=rdmw-fees-external-publishing"
PACKAGE = "ab75d56c-b1f9-403e-b960-fc823ca44db0"
PUBLISHER = "Queensland Department of Local Government, Water and Volunteers"
LICENCE = "Creative Commons Attribution 4.0"
FIELDS = ["ProductID", "WEB description", "FeeCurrent", "GST", "GSTCode", "Business Unit", "Department"]
AEST = timezone(timedelta(hours=10))
NOTICE = ("AUD assumed. Use the complete description, including any rate basis, dates and conditions. "
          "Some entries omit units or refer to other clauses. No total or applicability determined.")
ID = re.compile(r"[1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+")
MONEY = re.compile(r"\$(?:0|[1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+)\.[0-9]{2}")


class InputError(ValueError):
    pass


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def download(meta):
    resource_id = "4f2ce817-1745-4865-9a4e-86445bdcefbe"
    reply = empty_page.no_error(nzfetch.fetch_json(API, allowed_hosts={"www.data.qld.gov.au"}, same_page=True))
    dataset = reply["result"]
    if (reply["success"] is not True or dataset["id"] != PACKAGE
            or dataset["license_title"] != LICENCE):
        raise ValueError("Check catalogue identity and licensing")
    resource, = [r for r in dataset["resources"] if r["id"] == resource_id]
    if sum(r["state"] == "active" and r["format"].upper() == "CSV" for r in dataset["resources"]) != 1:
        raise ValueError("Check for a split fee schedule")
    prefix = f"{HOST}/dataset/{PACKAGE}/resource/{resource_id}/download/"
    url = resource["url"]
    if (resource["state"] != "active" or resource["format"].upper() != "CSV"
            or not url.startswith(prefix) or not re.fullmatch(r"[a-z0-9-]+\.csv", url[len(prefix):])):
        raise ValueError("Unexpected CSV resource")
    # CKAN supplies a timestamp without an explicit zone. Use its calendar date only.
    modified = datetime.fromisoformat(resource["last_modified"].replace("Z", "+00:00")).date()
    age = (datetime.now(timezone.utc).date() - modified).days
    if age < 0:
        raise ValueError("Future resource date")
    today = datetime.now(AEST).date()
    year = today.year if today.month >= 7 else today.year - 1
    period = f"FY {year}-{(year + 1) % 100:02d}"
    if resource["description"].strip() != period + " data":
        raise ValueError("Missing or out-of-period annual fee schedule, expected " + period)
    meta.update(latest_data=period, csv_modified=modified.isoformat(), csv_url=url,
                timezone="Australia/Brisbane", currency="AUD", scope=NOTICE)
    if age > 400:
        meta["scope"] += " The fee file is over 400 days old."
    time.sleep(10)
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.data.qld.gov.au"})
    # The portal answers from its file store, under the same resource ID and file name.
    store = re.escape(HOST) + r"/[a-z0-9-]+/resources/" + re.escape(resource_id + "/" + url[len(prefix):])
    if final != url and not re.fullmatch(store, final.partition("?")[0]):
        raise ValueError("Download redirected to another file")
    # Check the publisher's file checksum before filtering, including line endings.
    if hashlib.md5(body, usedforsecurity=False).hexdigest() != resource["hash"]:
        raise ValueError("Download changed or incomplete")
    return body



def select(body, args, meta):
    reader = csv.reader(io.StringIO(body.decode("utf-8-sig"), newline=""), strict=True)
    if next(reader, None) != FIELDS:
        raise ValueError("Unexpected water fee columns")
    raw = list(reader)
    if not raw:
        raise ValueError("The fee file has no rows and does not say that there are none")
    # Detect ambiguous product IDs before filtering, even if a duplicate has a broken fee.
    ids = Counter(r[0].strip().replace(",", "") for r in raw if r)
    rows, skipped = [], []
    for pos, values in enumerate(raw, 1):
        try:
            code, description, amount, gst, gst_code, unit, department = (v.strip() for v in values)
            product = code.replace(",", "")
            if not ID.fullmatch(code) or ids[product] != 1:
                raise ValueError("invalid or duplicate ID")
            if not description or "\ufffd" in description or not MONEY.fullmatch(amount):
                raise ValueError("missing description or invalid amount")
            if gst not in ("Yes", "No") or unit != "DLGWV" or "Queensland " + department != PUBLISHER:
                raise ValueError("check GST or department")
        except ValueError as exc:
            skipped.append(dict(data_row=pos, reason=str(exc)))
            continue
        if args.product and product != args.product.replace(",", ""):
            continue
        if plain(args.item) not in plain(description):
            continue
        rows.append(dict(data_row=pos, product_id=code, description=description,
                         fee=amount, gst=gst, gst_code=gst_code or None))
    meta.update(total=len(raw), returned=len(rows), paging_complete=True,
                partial=bool(skipped), skipped_count=len(skipped), skipped_rows=skipped)
    if len(raw) == len(skipped):
        raise ValueError("No verifiable water fees")
    if not rows:
        if skipped:
            raise ValueError("No verified match in partial fee schedule")
        raise InputError("No matching water fee")
    return result_envelope(rows, meta)


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--product", help="Exact product ID, with or without thousands separators")
    parser.add_argument("--item", help="Part of the published description")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.product is not None and not ID.fullmatch(args.product):
            raise InputError("Supply a numeric product ID")
        if args.item is not None and not plain(args.item):
            raise InputError("Supply nonblank search text")
        body = download(meta)
        meta.update(retrieved_at=provenance(SOURCE_URL, PUBLISHER)["retrieved_at"])
        return select(body, args, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, csv.Error) as exc:
        return error_envelope(6, f"Cannot verify water fee data: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], SOURCE_URL, file=sys.stderr)
    else:
        print(PUBLISHER, m["licence"], SOURCE_URL)
        print(m["latest_data"], m["timezone"], "CSV modified", m["csv_modified"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "CSV rows. Full file read.", m["scope"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped_rows"])
        for r in data["results"]:
            print(r["product_id"], " ".join(r["description"].split()), r["fee"], "GST " + r["gst"],
                  "GST code " + (r["gst_code"] or "unknown"), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
