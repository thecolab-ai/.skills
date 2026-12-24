#!/usr/bin/env python3
"""Read Queensland victim support directory entries and their published region tags."""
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
import nzfetch

from provenance import error_envelope, provenance, result_envelope

HOST = "https://www.data.qld.gov.au"
SOURCE_URL = HOST + "/dataset/list-of-victim-support-services"
API = HOST + "/api/3/action/package_show?id=list-of-victim-support-services"
PACKAGE = "7ea8cfaf-2842-4ee0-a2db-0c260da1d08e"
PUBLISHER = "Queensland Department of Youth Justice and Victim Support"
LICENCE = "Creative Commons Attribution 3.0"
FIELDS = ["Name", "Service region", "Search region", "Description", "Phone", "Website",
          "Category", "Audience", "Support services"]
NOTICE = ("Directory only. Region matches an exact label in either region column. "
          "Statewide or nationwide entries without that label are excluded by a local filter. "
          "Audience and support tags can be absent. Contacts, coverage and availability unverified.")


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
    resource_id = "e4b30413-1b44-4010-b449-c9aab4efa121"
    reply = nzfetch.fetch_json(API, allowed_hosts={"www.data.qld.gov.au"}, same_page=True)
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
    if age > 14:
        meta["warnings"].append("File over 14 days old. Provider details may be stale.")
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


def tags(value):
    return [s.strip() for s in value.split("|") if s.strip()]


def entry(raw, pos):
    if len(raw) != len(FIELDS) or any("\ufffd" in v for v in raw):
        raise ValueError("Unreadable listing")
    name, service, search, description, phone, website, category, audience, support = (
        " ".join(v.split()) for v in raw)
    if not name:
        raise ValueError("Unknown provider")
    row = dict(data_row=pos, name=name, service_regions=tags(service), search_regions=tags(search),
               description=description or None, phone=phone or None, website=website or None,
               category=category or None, audience=audience or None, support=tags(support))
    missing = [k for k in ("service_regions", "search_regions", "description", "category", "website")
               if not row[k]]
    if phone and (not re.fullmatch(r"[0-9 ()-]+", phone) or len(re.sub(r"\D", "", phone)) not in (6, 10)):
        row["phone"] = None
        missing.append("phone")
    if website and not re.fullmatch(r"https?://[A-Za-z0-9.-]+\.[A-Za-z]+(?:/[^\s<>]*)?", website):
        row["website"] = None
        missing.append("website")
    return row, missing



def matches(args, row):
    regions = row["service_regions"] + row["search_regions"]
    return ((not args.region or plain(args.region) in map(plain, regions))
            and all(plain(getattr(args, key)) in plain(row[key])
                    for key in ("name", "category", "audience"))
            and (not args.support or any(plain(args.support) in plain(tag) for tag in row["support"])))


def select(body, args, meta):
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = body.decode("cp1252", errors="replace")
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    if next(reader, None) != FIELDS:
        raise ValueError("Changed directory header")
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
        if matches(args, row):
            results.append(row)
    meta.update(total=total, returned=len(results), paging_complete=True, scope=NOTICE,
                partial=bool(skipped or unknown), skipped_count=len(skipped), skipped_rows=skipped,
                unknown=unknown)
    if total and total == len(skipped):
        raise ValueError("No verifiable provider listings")
    if not total:
        meta["scope"] += " No entries listed in this directory. Current availability unknown."
    elif not results:
        if meta["partial"] or meta["warnings"]:
            raise ValueError("No verified match in incomplete or stale directory")
        raise InputError("No matching provider listing")
    return result_envelope(results, meta)


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="Part of the published service name")
    parser.add_argument("--region", help="Exact Service region or Search region tag")
    parser.add_argument("--category", help="Part of the category")
    parser.add_argument("--audience", help="Part of a published audience tag")
    parser.add_argument("--support", help="Part of one support tag")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE + " Australia")
    try:
        args = parser.parse_args(argv)
        for value in (args.name, args.region, args.category, args.audience, args.support):
            if value is not None and not plain(value):
                raise InputError("Supply nonblank filters")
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
        return error_envelope(6, f"Cannot verify victim directory data: {exc}", meta)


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
            print(r["data_row"], r["name"], r["category"] or "category unknown", sep=" | ")
            for key in ("service_regions", "search_regions", "support"):
                print(key, " | ".join(r[key]) or "unknown")
            print("Audience", r["audience"] or "unknown")
            print(r["description"] or "Description unknown")
            print(r["phone"] or "Phone unknown", r["website"] or "website unknown", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
