#!/usr/bin/env python3
"""Find Queensland BoatSafe providers by service area, listed locality and licence type."""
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
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

from provenance import error_envelope, provenance, result_envelope

HOST = "https://www.data.qld.gov.au"
SOURCE_URL = HOST + "/dataset/boatsafe-training-organisations"
API = HOST + "/api/3/action/package_show?id=boatsafe-training-organisations"
PACKAGE = "2371a20b-ddb9-4ddc-b5de-788e1e0e51c8"
PUBLISHER = "Queensland Department of Transport and Main Roads"
LICENCE = "Creative Commons Attribution 3.0"
FIELDS = ["Title", "Description", "Keywords", "Address 1", "Address 2", "Suburb", "State", "Postcode",
          "Latitude", "Longitude", "Phone", "Mobile1", "Mobile2", "Boat", "PWC", "Website", "Area serviced", "URL"]
NOTICE = ("Area serviced and address suburb can differ. Repeated listings retained. "
          "Boat and PWC are the register flags. Availability and current approval unknown.")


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
    resource_id = "dcd4980a-adc2-4c60-bd0f-2478f983ff91"
    reply = empty_page.no_error(nzfetch.fetch_json(API, allowed_hosts={"www.data.qld.gov.au"}, same_page=True))
    dataset = reply["result"]
    if (reply["success"] is not True or dataset["id"] != PACKAGE
            or dataset["license_title"] != LICENCE):
        raise ValueError("Check catalogue identity and licensing")
    resource, = [r for r in dataset["resources"] if r["id"] == resource_id]
    if sum(r["state"] == "active" and r["format"].upper() == "CSV" for r in dataset["resources"]) != 1:
        raise ValueError("Check for a split register")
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
    if age > 90:
        meta["warnings"].append("File over 90 days old. Provider details may be stale.")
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


def entry(raw, pos):
    if len(raw) != len(FIELDS) or any("\ufffd" in v for v in raw):
        raise ValueError("Invalid row")
    data = dict(zip(FIELDS, (" ".join(v.split()) for v in raw)))
    if not data["Title"] or data["State"].casefold() != "qld":
        raise ValueError("Missing organisation or unexpected state")
    link = re.fullmatch(r"\[[^\]]+\] *\((https?://[A-Za-z0-9.-]+(?:/[^()\s<>]*)?)\)", data["Website"])
    row = dict(data_row=pos, provider=data["Title"], suburb=data["Suburb"] or None,
               postcode=data["Postcode"] if re.fullmatch("[0-9]{4}", data["Postcode"]) else None,
               area_serviced=data["Area serviced"] or None,
               website=link[1] if link else None)
    for field in ("Boat", "PWC"):
        row[field.lower()] = data[field] if data[field] in {"Yes", "No"} else None
    missing = [key for key, value in row.items() if value is None and (key != "website" or data["Website"])]
    return row, missing



def select(body, args, meta):
    reader = csv.reader(io.StringIO(body.decode("utf-8-sig"), newline=""), strict=True)
    if next(reader, None) != FIELDS:
        raise ValueError("Changed BoatSafe CSV columns")
    results, skipped, unknown = [], [], []
    total = 0
    for total, raw in enumerate(reader, 1):
        try:
            row, missing = entry(raw, total)
        except ValueError:
            skipped.append(total)
            continue
        if missing:
            unknown.append(dict(data_row=total, fields=missing))
        if (plain(args.provider) in plain(row["provider"])
                and plain(args.area) in plain(row["area_serviced"])
                and (not args.suburb or plain(args.suburb) == plain(row["suburb"]))
                and (not args.postcode or args.postcode == row["postcode"])
                and (not args.course or row[args.course] == "Yes")):
            results.append(row)
    meta.update(total=total, returned=len(results), paging_complete=True, scope=NOTICE,
                partial=bool(skipped or unknown), skipped_count=len(skipped), skipped_rows=skipped,
                unknown=unknown)
    if total and total == len(skipped):
        raise ValueError("No verifiable provider listings")
    if not total:
        raise ValueError("The file has no entries, which cannot be confirmed")
    if not results:
        if meta["partial"] or meta["warnings"]:
            raise ValueError("No verified match in incomplete or stale register")
        raise InputError("No matching provider listing")
    return result_envelope(results, meta)


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--provider", help="Part of the organisation title")
    parser.add_argument("--area", help="Part of the published area serviced")
    parser.add_argument("--suburb", help="Exact listed address suburb")
    parser.add_argument("--postcode", help="Four-digit postcode")
    parser.add_argument("--course", choices=["boat", "pwc"], help="Require a Yes in this column")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE + " Australia")
    try:
        args = parser.parse_args(argv)
        for value in (args.provider, args.area, args.suburb):
            if value is not None and not plain(value):
                raise InputError("Supply nonblank filters")
        if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
            raise InputError("Supply a four-digit postcode")
        meta["warnings"] = []
        body = download(meta)
        meta.update(retrieved_at=provenance(SOURCE_URL, PUBLISHER)["retrieved_at"])
        return select(body, args, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, csv.Error) as exc:
        return error_envelope(6, f"Cannot verify BoatSafe data: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], SOURCE_URL, file=sys.stderr)
    else:
        print(PUBLISHER, m["licence"], SOURCE_URL)
        print(m["csv_url"], "updated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "CSV rows. Full file read.", m["scope"])
        for warning in m["warnings"]:
            print(warning)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped_rows"], "Unknown in file", m["unknown"])
        for r in data["results"]:
            print(r["data_row"], r["provider"], "area", r["area_serviced"] or "unknown",
                  "listed suburb", r["suburb"] or "unknown", r["postcode"] or "unknown",
                  "Boat", r["boat"] or "unknown", "PWC", r["pwc"] or "unknown",
                  r["website"] or "website unknown", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
