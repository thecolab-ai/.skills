#!/usr/bin/env python3
"""Read Queensland Seniors and Carer discount listings or Companion Card venues."""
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
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

from provenance import error_envelope, provenance, result_envelope

HOST = "https://www.data.qld.gov.au"
SOURCE_URL = HOST + "/dataset/business-discount-directory"
API = HOST + "/api/3/action/package_show?id=business-discount-directory"
PACKAGE = "fac8c9a4-03d5-44c6-9a9e-bb81085b0a44"
PUBLISHER = "Queensland Government"
LICENCE = "Creative Commons Attribution 4.0"
OFFERS = ("Trading Name,Outlet Name,Website,Outlet Address,Outlet Suburb,Outlet Postcode,"
          "Telephone Number,Online Mail Order Flag,Australia Wide Flag,Overseas Flag,"
          "Senior Scheme Flag,Carer Scheme Flag,Business Category,Discount,Latitude,"
          "Longitude,Mobile Business Flag,Parent Business Category").split(",")
VENUES = "Name,Category,Website,Address,Suburb,Postcode,Phone No,Latitude,Longitude".split(",")
NOTICE = ("Directory rows can repeat or be out of date. Current participation and prices unknown. "
          "Scheme flags do not override offer terms. Amounts in AUD. Queensland time AEST (UTC+10).")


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


def download(venues, meta):
    resource_id = ("5da0fa14-33a2-4046-9f94-f96a90819b15" if venues
                   else "33159533-c2ee-4e11-902d-e2d250e2c84c")
    reply = nzfetch.fetch_json(API, allowed_hosts={"www.data.qld.gov.au"}, same_page=True)
    dataset = reply["result"]
    if (reply["success"] is not True or dataset["id"] != PACKAGE
            or dataset["license_title"] != LICENCE):
        raise ValueError("Check catalogue identity and licensing")
    resource, = [r for r in dataset["resources"] if r["id"] == resource_id]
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
    meta.update(latest_data=modified.isoformat(), csv_url=url)
    if age > 62:
        meta["warnings"].append("Potentially stale monthly directory, resource over 62 days old")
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


def entry(raw, venues, year):
    columns = VENUES if venues else OFFERS
    r = dict(zip(columns, (v.strip() or None for v in raw), strict=True))
    prefix = "" if venues else "Outlet "
    result = dict(name=r["Name" if venues else "Trading Name"], website=r["Website"],
                  address=r[prefix + "Address"], suburb=r[prefix + "Suburb"],
                  postcode=r[prefix + "Postcode"], category=r["Category" if venues else "Business Category"])
    if not result["name"] or (result["postcode"] and not re.fullmatch("[0-9]{4}", result["postcode"])):
        raise ValueError("Missing name or malformed postcode")
    if venues:
        return result
    flags = {k: r[k] for k in columns if k.endswith(" Flag")}
    if not r["Discount"] or any(v not in ("Yes", "No") for v in flags.values()):
        raise ValueError("Missing offer or unknown flag")
    result.update(outlet=r["Outlet Name"], parent_category=r["Parent Business Category"],
                  discount=r["Discount"], flags=flags)
    if any(int(y) < year for y in re.findall(r"\b20[0-9]{2}\b", r["Discount"])):
        result["warning"] = "Text mentions a prior year. Offer may have expired."
    return result



def matches(row, args):
    if args.card != "companion":
        key = "Senior Scheme Flag" if args.card == "seniors" else "Carer Scheme Flag"
        if row["flags"][key] != "Yes":
            return False
    return ((not args.postcode or args.postcode == row["postcode"])
            and (not args.suburb or plain(args.suburb) == plain(row["suburb"]))
            and any(plain(args.name) in plain(row.get(k)) for k in ("name", "outlet"))
            and any(plain(args.category) in plain(row.get(k)) for k in ("category", "parent_category")))


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("card", choices=["seniors", "carer", "companion"])
    parser.add_argument("--name", help="Part of a trading, outlet or venue name")
    parser.add_argument("--category", help="Part of a category or parent category")
    parser.add_argument("--suburb", help="Exact published locality")
    parser.add_argument("--postcode")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        for key in ("name", "category", "suburb", "postcode"):
            if getattr(args, key) is not None and not plain(getattr(args, key)):
                raise InputError(f"Empty --{key}")
        if args.postcode and not re.fullmatch("[0-9]{4}", args.postcode):
            raise InputError("Use a four-digit postcode")
        venues = args.card == "companion"
        meta.update(card=args.card, scope=NOTICE, warnings=[])
        body = download(venues, meta)
        meta.update(retrieved_at=provenance(SOURCE_URL, PUBLISHER)["retrieved_at"])
        reader = csv.reader(io.StringIO(body.decode("utf-8-sig"), newline=""), strict=True)
        if next(reader, None) != (VENUES if venues else OFFERS):
            raise ValueError("Directory columns changed")
        year = datetime.now(timezone(timedelta(hours=10))).year
        selected, skipped = [], []
        total = 0
        for total, raw in enumerate(reader, 1):
            try:
                row = entry(raw, venues, year)
            except ValueError as exc:
                skipped.append(dict(data_row=total, reason=str(exc)))
                continue
            if matches(row, args):
                selected.append(row)
        if total and total == len(skipped):
            raise ValueError("No readable directory entries")
        meta.update(total=total, returned=len(selected), paging_complete=True,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        if not total:
            meta["scope"] += " No entries listed in this directory. Current availability unknown."
        elif not selected:
            if skipped:
                raise ValueError("No readable matches. Skipped rows may match.")
            raise InputError("No matching directory entries. Location and category can be blank.")
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, csv.Error) as exc:
        return error_envelope(6, f"Cannot verify directory: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(PUBLISHER, LICENCE, SOURCE_URL)
        print(m["csv_url"], "modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["card"], m["returned"], "of", m["total"], "CSV rows. Full file read.", m["scope"])
        for warning in m["warnings"]:
            print(warning)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        for row in data["results"]:
            print()
            for key, value in row.items():
                print(key, "—", value if value is not None else "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
