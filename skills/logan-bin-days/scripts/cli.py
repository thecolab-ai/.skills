#!/usr/bin/env python3
"""Read Logan City Council bin collection schedules by suburb, street or starting house number."""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "services5.arcgis.com"
URL = ("https://services5.arcgis.com/ZUCWDRj8F77Xo351/ArcGIS/rest/services/"
       "Logan_City_Bin_Collection/FeatureServer/0")
OWNER = "Logan City Council"
NOTICE = ("Matching records may cover multiple properties, units and services. Missing weeks are unknown. "
          "Week labels only. No collection dates or holiday changes. Brisbane AEST (UTC+10).")
GROUP = "Collection_Day,Recycling_Week,Green_Waste_Week"
STATS = json.dumps([dict(statisticType="count", onStatisticField="OBJECTID", outStatisticFieldName="n")])


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def location(value):
    clean = " ".join(value.upper().split())
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9 .'-]{0,99}", clean):
        raise argparse.ArgumentTypeError("use a literal suburb or street name")
    return clean.replace("'", "''")


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--suburb", type=location, required=True, help="exact suburb")
    p.add_argument("--street", type=location, help="exact street including full street type")
    p.add_argument("--number", help="exact starting house number only, requires street")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    clauses = [f"Suburb='{args.suburb}'"]
    if args.street:
        clauses.append(f"Street='{args.street}'")
    if args.number is not None:
        if not args.street or not re.fullmatch(r"[0-9]{1,6}[A-Za-z]?", args.number):
            p.error("supply --street and a starting number, optionally with one letter")
        clauses.append(f"Start_House_Number='{args.number.upper()}'")
    return " AND ".join(clauses)


def instant(ms):
    if type(ms) is not int or ms <= 0:
        raise ValueError("invalid edit timestamp")
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)


def fetch(path="", **params):
    url = URL + path + "?" + urlencode(dict(f="json", **params))
    data = nzfetch.fetch_json(url, timeout=15, allowed_hosts=[HOST], max_bytes=1000000)
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit", False) is not False:
        raise ValueError("ArcGIS error or truncated response")
    return data


def lookup(where):
    stamp = instant(fetch()["editingInfo"]["dataLastEditDate"])
    if not timedelta(0) <= datetime.now(timezone.utc) - stamp <= timedelta(days=120):
        raise ValueError("stale or future council layer")
    count = fetch("/query", where=where, returnCountOnly="true")["count"]
    if type(count) is not int or count < 0:
        raise ValueError("invalid record count")
    if count == 0:
        raise InvalidInput("no matching records, check spelling, full street type or omit the house number")
    features = fetch("/query", where=where, groupByFieldsForStatistics=GROUP,
                     outStatistics=STATS, returnGeometry="false")["features"]
    if not isinstance(features, list) or not features:
        raise ValueError("missing grouped results")
    results, seen = [], set()
    for feature in features:
        row = feature["attributes"]
        day, recycling, green = (row[k] for k in GROUP.split(","))
        if day not in ("MON", "TUE", "WED", "THU", "FRI"):
            raise ValueError("unknown collection day")
        if any(week not in ("Week 1", "Week 2", None) for week in (recycling, green)):
            raise ValueError("unknown collection week")
        key = (day, recycling, green)
        if key in seen or type(row["n"]) is not int or row["n"] <= 0:
            raise ValueError("invalid schedule count or duplicate group")
        seen.add(key)
        results.append(dict(collection_day=day, recycling_week=recycling, green_waste_week=green,
                            matching_records=row["n"]))
    if sum(r["matching_records"] for r in results) != count:
        raise ValueError("incomplete or changing collection layer")
    meta = provenance(URL, OWNER, licence="CC BY 3.0 Australia", latest_data=stamp.isoformat())
    meta.update(total_records=count, total_schedules=len(results), paging_finished=True, warning=NOTICE)
    return sorted(results, key=lambda r: -r["matching_records"]), meta


def display(rows, meta):
    print(f"{OWNER} | {URL}\nRetrieved {meta['retrieved_at']} | layer edited {meta['latest_data']}\n{NOTICE}")
    print(f"All {len(rows)} schedules in {meta['total_records']} matching records")
    for r in rows:
        print(f"Records {r['matching_records']} | {r['collection_day']} | recycling "
              f"{r['recycling_week'] or 'unknown'} | green waste {r['green_waste_week'] or 'unknown'}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv
    try:
        args = arguments(argv)
        rows, meta = lookup(args)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid collection layer: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    if machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
