#!/usr/bin/env python3
"""Read the NSW Government Have Your Say public consultation index."""
import html
import unicodedata
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.nsw.gov.au"
URL = ROOT + "/have-your-say"
ENDPOINT = ROOT + "/api/v1/elasticsearch/prod_content/_search"
PUBLISHER = "© State of New South Wales. For current information go to www.nsw.gov.au."
LICENCE = "CC BY 4.0 with exceptions"
REGIONS = ("Central Coast", "Central West and Orana", "Far West", "Hunter", "Illawarra-Shoalhaven",
           "New England and North West", "North Coast", "Riverina Murray", "South East and Tablelands",
           "Sydney", "Western Sydney")
TOPICS = ("Community Services", "Economy", "Education", "Environment", "Health", "Infrastructure",
          "Planning", "Policy", "Regulation", "Technology", "Emergencies", "Police and Justice", "Transport")
NOTE = ("Index dates in Australia/Sydney. Check each project page for exact cutoffs and availability. "
        "The index can differ from the project page.")
SCOPE = {"bool": {"filter": [{"term": {"type": "consultation"}},
                             {"range": {"consultation_end_date": {"gte": "now"}}}]}}
QUERY = {
    "from": 0, "size": 200, "sort": [{"consultation_end_date": "asc"}],
    "query": SCOPE,
    # Even a zero-hit response must show that our search body was processed.
    "aggs": {"consultation_scope": {"filter": SCOPE}},
    "_source": ["title", "url", "agency_name", "name_consultation_topic", "name_affected_regions",
                "consultation_statewide", "consultation_start_date", "consultation_end_date", "status"],
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fold(value):
    return plain(value)


def canonical(value, choices):
    return next((label for label in choices if fold(label) == fold(value)), value)


def labels(values, allowed=None):
    if (not isinstance(values, list) or not values or
            any(not isinstance(s, str) or not s.strip() or "\ufffd" in s or
                (allowed and s not in allowed) for s in values)):
        raise ValueError("Missing or unexpected consultation labels")
    return [s.strip() for s in values]


def single(row, key, kind):
    items = row[key]
    if not isinstance(items, list) or len(items) != 1 or type(items[0]) is not kind:
        raise ValueError(f"Bad consultation field {key}")
    return items[0]


def parse(data, now, warnings=None):
    shards, hits = data["_shards"], data["hits"]
    items, total = hits["hits"], hits["total"]
    if ("next" in data or "next" in hits or "error" in data
            or data.get("terminated_early", False) is not False or data["timed_out"] is not False
            or any(type(shards[k]) is not int for k in ("failed", "successful", "total"))
            or type(shards.get("skipped", 0)) is not int or not 0 <= shards.get("skipped", 0) <= shards["total"]
            or shards.get("failures") or shards["failed"] != 0 or not 0 < shards["successful"] == shards["total"]
            or total["relation"] != "eq" or not isinstance(items, list) or type(total["value"]) is not int
            or len(items) != total["value"] or len(items) > QUERY["size"]):
        raise ValueError("Partial or oversized consultation index")
    if not items and (set(data) - {"took", "timed_out", "terminated_early", "_shards", "hits"}
                      or hits["max_score"] is not None or set(hits) != {"total", "max_score", "hits"}):
        raise ValueError("Unrecognised empty consultation index")
    zone = ZoneInfo("Australia/Sydney")
    seen = set()
    rows = []
    if warnings is None:
        warnings = []
    for index, item in enumerate(items, 1):
        title = f"entry {index}"
        try:
            row = item["_source"]
            title, = labels(row["title"])
            path = single(row, "url", str)
            if (not re.fullmatch(r"/have-your-say/[a-z0-9-]+", path)
                    or not single(row, "status", bool)):
                raise ValueError("Duplicate, unpublished or invalid consultation")
            if path in seen:
                raise ValueError("Duplicate consultation URL")
            statewide = single(row, "consultation_statewide", bool)
            regions = [] if statewide and not row.get("name_affected_regions") else labels(
                row["name_affected_regions"], REGIONS)
            start = datetime.fromtimestamp(single(row, "consultation_start_date", int), zone)
            end = datetime.fromtimestamp(single(row, "consultation_end_date", int), zone)
            if start > end or end < now:
                raise ValueError("Reversed dates or expired entries in NSW index")
            try:
                agencies = labels(row.get("agency_name"))
            except ValueError:
                agencies = None
                warnings.append(f"{title}: agency unknown")
            rows.append(dict(title=title, url=ROOT + path, agencies=agencies,
                             topics=labels(row["name_consultation_topic"], TOPICS), statewide=statewide,
                             regions=regions, start_date=start.date().isoformat(), end_date=end.date().isoformat()))
        except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
            warnings.append(f"Skipped {title}: {exc}")
            continue
        seen.add(path)
    if items and not rows:
        raise ValueError("No verifiable consultation entries")
    return sorted(rows, key=lambda x: (x["end_date"], x["title"]))


def fetch_index(query):
    payload = json.dumps(query).encode()
    url = ENDPOINT
    for attempt in range(2):
        raw, _, final = nzfetch.fetch_bytes(
            url, data=payload, headers={"Content-Type": "application/json"},
            allowed_hosts={"www.nsw.gov.au"}, timeout=14, max_bytes=2_000_000,
            accept="application/json,*/*", expect_json=True)
        if final == url:
            break
        # A redirect can drop the POST body. Discard its response and repeat
        # the same search once, only on the canonical trailing-slash URL.
        if not attempt and final == ENDPOINT + "/":
            url = final
            continue
        raise ValueError("Unexpected NSW search redirect")
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Unexpected search response")
    status = data.get("status") if isinstance(data, dict) else None
    if status in (401, 403, 429):
        raise nzfetch.Blocked(f"Consultation search denied access ({status})")
    if type(status) is int and 500 <= status < 600:
        raise nzfetch.FetchError(f"Consultation search unavailable ({status})")
    count = data.pop("aggregations")["consultation_scope"]["doc_count"]
    if type(count) is not int or count != data["hits"]["total"]["value"]:
        raise ValueError("Unverified consultation search scope")
    return data


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    cmd = parser.add_subparsers(required=True).add_parser("find", allow_abbrev=False)
    cmd.add_argument("title", nargs="?")
    cmd.add_argument("--region", choices=REGIONS, type=lambda s: canonical(s, REGIONS))
    cmd.add_argument("--topic", choices=TOPICS, type=lambda s: canonical(s, TOPICS))
    cmd.add_argument("--agency", help="substring of an agency name")
    cmd.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.title is not None and not fold(args.title):
            raise InputError("Supply title text or omit it")
        if args.agency is not None and not fold(args.agency):
            raise InputError("Supply agency text or omit it")
        data = fetch_index(QUERY)
        warnings = []
        rows = parse(data, datetime.now(timezone.utc), warnings)
    except (ValueError, KeyError, TypeError, OSError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message = f"Cannot verify NSW consultation index: {exc}" if code == 6 else str(exc)
        return error_envelope(code, message, provenance(URL, PUBLISHER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    results = [r for r in rows if (not args.title or fold(args.title) in fold(r["title"]))
               and (not args.region or r["statewide"] or args.region in r["regions"])
               and (not args.topic or args.topic in r["topics"])
               and (not args.agency or any(fold(args.agency) in fold(a) for a in r["agencies"] or []))]
    meta = provenance(URL, PUBLISHER, licence=LICENCE)
    meta.update(total=len(rows), returned=len(results), paging_complete=True, note=NOTE,
                time_zone="Australia/Sydney")
    if warnings:
        meta.update(partial=True, skipped=len(data["hits"]["hits"]) - len(rows))
    if not rows:
        meta["note"] = "No consultations listed. Other opportunities remain unknown. " + NOTE
    elif not results and (meta.get("skipped") or (args.agency and warnings)):
        return error_envelope(6, "No verified match in partial index. " + " ".join(warnings), meta)
    elif not results:
        meta["note"] = "No matches in the listed consultations. Other opportunities remain unknown. " + NOTE
    result = result_envelope(results, meta)
    if warnings:
        result["warnings"] = warnings
    return result


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} | {LICENCE} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} matches in {meta['total']} verified listings. {meta['note']}")
        if meta.get("skipped"):
            print(f"Skipped {meta['skipped']} entries")
        for warning in data.get("warnings", []):
            print(warning)
        for row in data["results"]:
            area = "Statewide" if row["statewide"] else ", ".join(row["regions"])
            print(f"\n{row['start_date']} to {row['end_date']} | {row['title']} | {area}")
            print(", ".join(row["agencies"] or ["Agency unknown"]), "|", ", ".join(row["topics"]), "|", row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
