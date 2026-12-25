#!/usr/bin/env python3
"""Search a dated Queensland Concessions Finder directory by scheme or keyword."""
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
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

from provenance import error_envelope, provenance, result_envelope

HOST = "https://www.data.qld.gov.au"
SOURCE_URL = HOST + "/dataset/concessions-finder"
API = HOST + "/api/3/action/package_show?id=concessions-finder"
PACKAGE = "1ecaa802-6a5c-4d87-a32d-307f1b61798d"
PUBLISHER = "Queensland Government, Communities, Housing and Digital Economy"
LICENCE = "Creative Commons Attribution 4.0"
FIELDS = ["Funding agency", "Service ID", "Sub-program title", "Program title", "Eligibility", "Website",
          "Purpose", "Status", "Opening date (date format)", "Closing date (date format)",
          "How can I apply or get more information?"]
NOTICE = ("Directory snapshot only. Amounts (assumed AUD), links and conditions may be outdated. "
          "Current rates, application status and personal eligibility unknown. Check the programme source.")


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
    resource_id = "04a51e04-b9aa-4517-b26b-b7f4d40b024c"
    reply = empty_page.no_error(nzfetch.fetch_json(API, allowed_hosts={"www.data.qld.gov.au"}, same_page=True))
    dataset = reply["result"]
    if (reply["success"] is not True or dataset["id"] != PACKAGE
            or dataset["license_title"] != LICENCE):
        raise ValueError("Check catalogue identity and licensing")
    resource, = [r for r in dataset["resources"] if r["id"] == resource_id]
    if sum(r["state"] == "active" and r["format"].upper() == "CSV" for r in dataset["resources"]) != 1:
        raise ValueError("Check for a split directory")
    prefix = f"{HOST}/dataset/{PACKAGE}/resource/{resource_id}/download/"
    url = resource["url"]
    if (resource["state"] != "active" or resource["format"].upper() != "CSV"
            or not url.startswith(prefix) or not re.fullmatch(r"[a-z0-9_-]+\.csv", url[len(prefix):])):
        raise ValueError("Unexpected CSV resource")
    # CKAN supplies a timestamp without an explicit zone. Use its calendar date only.
    modified = datetime.fromisoformat(resource["last_modified"].replace("Z", "+00:00")).date()
    age = (datetime.now(timezone.utc).date() - modified).days
    if age < 0:
        raise ValueError("Future resource date")
    meta.update(latest_data=modified.isoformat(), csv_url=url, warnings=[])
    if age > 90:
        meta["warnings"].append("File over 90 days old. Treat entries as historical.")
    if modified.isoformat() <= "2026-06-29":
        meta["warnings"].append("Stale gas and electricity rebate amounts in this snapshot. "
                                "Use the Queensland electricity and gas rebates page for rates.")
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
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = body.decode("cp1252", errors="replace")
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    if next(reader, None) != FIELDS:
        raise ValueError("Unexpected directory columns")
    raw = list(reader)
    if not raw:
        raise ValueError("The directory file has no rows and does not say that there are none")
    ids = Counter(r[1].strip() for r in raw if len(r) > 1)
    rows, skipped, empty = [], [], []
    for pos, values in enumerate(raw, 1):
        try:
            agency, code, title, program, terms, website, purpose, state, start, end, info = (
                v.strip() for v in values)
            if not re.fullmatch("[0-9]+", code) or ids[code] != 1:
                raise ValueError("invalid or duplicate ID")
            if not any(v.strip() for v in values[2:]):
                empty.append(code)
                continue
            if not (title or program) or any("\ufffd" in v for v in values):
                raise ValueError("missing title or unreadable text")
        except ValueError as exc:
            skipped.append(dict(data_row=pos, reason=str(exc)))
            continue
        if args.id and code != args.id:
            continue
        if not any(plain(args.search) in plain(value) for value in (title, program, terms, purpose)):
            continue
        rows.append(dict(data_row=pos, service_id=code, funding_agency=agency or None,
                         title=title or None, program=program or None, purpose=purpose or None,
                         eligibility=terms or None, more_information=info or None, website=website or None,
                         listed_status=state or None, opening_date=start or None, closing_date=end or None))
    meta.update(total=len(raw), returned=len(rows), paging_complete=True, scope=NOTICE,
                partial=bool(skipped or empty), skipped_count=len(skipped) + len(empty),
                skipped_rows=skipped, empty_service_ids=empty)
    if len(raw) == meta["skipped_count"]:
        raise ValueError("No verifiable concession listings")
    if not rows:
        if skipped or args.id in empty:
            raise ValueError("No verified listing for this query in incomplete directory")
        raise InputError("No matching published entry in the dated directory. Current coverage unknown.")
    return result_envelope(rows, meta)


def lookup(argv):
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--id", help="Exact numeric directory service ID")
    parser.add_argument("--search", help="Part of a title, purpose or eligibility wording")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.id is not None and not re.fullmatch("[0-9]+", args.id):
            raise InputError("Supply a numeric service ID")
        if args.search is not None and not plain(args.search):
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
        return error_envelope(6, f"Cannot verify concessions data: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], SOURCE_URL, file=sys.stderr)
    else:
        print(PUBLISHER, m["licence"], SOURCE_URL)
        print("Snapshot", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "CSV rows. Full file read.", m["scope"])
        for warning in m["warnings"]:
            print(warning)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], "empty IDs", m["empty_service_ids"],
                  "other rows", m["skipped_rows"])
        for r in data["results"]:
            print(r["service_id"], r["program"] or "unknown", r["title"] or "unknown", sep=" | ")
            print("Purpose", r["purpose"] or "unknown")
            print("Eligibility", r["eligibility"] or "unknown")
            print("Information", r["more_information"] or r["website"] or "unknown")
            for key in ("listed_status", "opening_date", "closing_date"):
                if r[key]:
                    print(key, r[key])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
