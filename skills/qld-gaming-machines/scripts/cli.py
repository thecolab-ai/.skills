#!/usr/bin/env python3
"""Read monthly Queensland electronic gaming machine statistics."""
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
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from provenance import error_envelope, provenance, result_envelope

HOST = "www.data.qld.gov.au"
BASE = "https://www.data.qld.gov.au/dataset/"
API = "https://www.data.qld.gov.au/api/3/action/package_show?id="
PUBLISHER = "Queensland Department of Justice, Office of Liquor and Gaming Regulation"
AEST = timezone(timedelta(hours=10))
SOURCES = {
    "state": ("total-queensland-gaming-machine-data", "e8643f53-bd6f-480c-987f-6c5e8ea4bee6"),
    "lga": ("gaming-machine-data-by-local-government-areas", "91bda663-b60e-4032-b1bc-0b9baa32cdc9"),
    "sa2": ("gaming-machine-data-by-statistical-area-2", "27606d56-157b-4bfe-8882-78113de9cf9b"),
}
URL = BASE + SOURCES["state"][0]
COUNTS = ["Approved Sites", "Operational Sites", "Approved EGMs", "Operational EGMs"]
NOTE = ("Queensland month (AEST). Electronic gaming machines in clubs and hotels. Operational counts "
        "at month end. Metered win is player losses in AUD. Blank or unreleased values are unknown. "
        "Use published area names and counts as given, even if operational exceeds approved.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def download(scope):
    slug, resource_id = SOURCES[scope]
    response = empty_page.no_error(nzfetch.fetch_json(API + slug, allowed_hosts={HOST}, timeout=12, max_bytes=200000, same_page=True))
    package = response["result"]
    licence = "CC-BY-4.0" if scope == "sa2" else "CC-BY-3.0"
    if (response["success"] is not True or package["name"] != slug or package["license_id"] != licence
            or package["state"] != "active"):
        raise ValueError("unverified catalogue entry or licence")
    resource, = [r for r in package["resources"] if r["format"] == "CSV"]
    link = resource["url"]
    prefix = BASE + package["id"] + "/resource/" + resource_id + "/download/"
    if (resource["id"] != resource_id or resource["state"] != "active"
            or not link.startswith(prefix) or not re.fullmatch(r"[a-z0-9-]+\.csv", link[len(prefix):])):
        raise ValueError("unexpected CSV resource")
    time.sleep(10)
    raw, _, final = nzfetch.fetch_bytes(link, allowed_hosts={HOST}, timeout=20, max_bytes=4500000)
    # The portal answers from its file store, under the same resource ID and file name.
    store = re.escape("https://" + HOST) + r"/[a-z0-9-]+/resources/" + re.escape(resource_id + "/" + link[len(prefix):])
    if final != link and not re.fullmatch(store, final.partition("?")[0]):
        raise ValueError("Download redirected to another file")
    if hashlib.md5(raw, usedforsecurity=False).hexdigest() != resource["hash"]:
        raise ValueError("download differs from catalogue checksum")
    return raw.decode("utf-8-sig"), link


@lru_cache(maxsize=600)
def period(value):
    return datetime.strptime(value, "%B %Y").strftime("%Y-%m")


def count(value):
    if not value:
        return None
    if not re.fullmatch("[0-9]+", value):
        raise ValueError("unexpected count")
    return int(value)


def parse(source, scope, month, query):
    table = csv.reader(io.StringIO(source), strict=True)
    region = [] if scope == "state" else [scope.upper() + " Region"]
    amount = "Metered Win" if scope == "lga" else "Metered Win $"
    header = ["Month Year", *region, *COUNTS, amount]
    if next(table, []) != header:
        raise ValueError("changed gaming machine columns")
    seen, periods, matches = set(), set(), []
    for row in table:
        if len(row) != len(header):
            raise ValueError("incomplete CSV row")
        date = period(row[0])
        area = row[1].strip() if region else "Queensland"
        key = (date, area.casefold())
        if not area or key in seen:
            raise ValueError("missing or duplicate area for month")
        seen.add(key)
        periods.add(date)
        if date != month or query not in plain(area):
            continue
        sites, active_sites, machines, active_machines = map(count, row[-5:-1])
        win = row[-1]
        if win not in ("", "Not Released") and not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", win):
            raise ValueError("unrecognised metered win")
        matches.append(dict(month=date, region=area, approved_sites=sites, operational_sites=active_sites,
                            approved_machines=machines, operational_machines=active_machines,
                            metered_win_aud=win if win and win != "Not Released" else None,
                            publication="blank" if not win else "not released" if win == "Not Released" else "published"))
    if not periods:
        raise ValueError("the file has a header and no rows, so it does not say that nothing is recorded")
    newest = max(periods)
    now = datetime.now(AEST)
    lag = (now.year - int(newest[:4])) * 12 + now.month - int(newest[-2:])
    if lag < 1:
        raise ValueError(f"unconfirmed latest month {newest}")
    if month not in periods:
        raise InputError(f"no records for {month} in this file ({min(periods)} to {newest})")
    if not matches:
        raise InputError("no published match for this area and month")
    return matches, len(seen), newest, lag


def search(args):
    if not re.fullmatch(r"[1-9][0-9]{3}-(?:0[1-9]|1[0-2])", args.month):
        raise InputError("use YYYY-MM")
    scope = "lga" if args.lga is not None else "sa2" if args.sa2 is not None else "state"
    query = plain(getattr(args, scope, ""))
    if scope != "state" and not query:
        raise InputError("enter part of an area name")
    raw, link = download(scope)
    rows, total, latest, lag = parse(raw, scope, args.month, query)
    meta = provenance(BASE + SOURCES[scope][0], PUBLISHER, latest_data=latest,
                      licence="CC BY 4.0" if scope == "sa2" else "CC BY 3.0 AU")
    meta.update(source_rows=total, returned=len(rows), scope=scope, complete=True, download_url=link, note=NOTE)
    if lag > 3:
        meta["note"] += " The latest month in this file is over three months old."
    return result_envelope(rows, meta)


def display(payload):
    meta = payload["meta"]
    print(PUBLISHER, meta["licence"], "|", meta["returned"], "of", meta["source_rows"], "| latest", meta["latest_data"])
    print(meta["source_url"], "| retrieved", meta["retrieved_at"])
    print(meta["note"])
    print("Month | Region | Sites approved / operational | Machines approved / operational | Metered win AUD")
    for row in payload["results"]:
        a, b, c, d = [row[k] if row[k] is not None else "unknown" for k in
                      ("approved_sites", "operational_sites", "approved_machines", "operational_machines")]
        print(row["month"], "|", row["region"], "|", a, "/", b, "|", c, "/", d, "|",
              row["metered_win_aud"] or row["publication"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("month", help="YYYY-MM")
    place = parser.add_mutually_exclusive_group()
    place.add_argument("--lga", help="part of local government area")
    place.add_argument("--sa2", help="part of statistical area level 2")
    parser.add_argument("--json", action="store_true")
    machine = "--json" in argv
    retry = None
    try:
        payload = search(parser.parse_args(argv))
        if machine:
            print(json.dumps(payload, ensure_ascii=False, allow_nan=False))
        else:
            display(payload)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, csv.Error, AttributeError) as exc:
        code, message = 6, f"gaming statistics error: {exc}"
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(URL, PUBLISHER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
