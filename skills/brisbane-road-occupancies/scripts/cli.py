#!/usr/bin/env python3
"""Read planned Brisbane road occupancies, excluding personal contacts."""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402

HOST = "data.brisbane.qld.gov.au"
DATASET = f"https://{HOST}/api/explore/v2.1/catalog/datasets/planned-temporary-road-occupancies"
STREETS = ("road_primary", "1st_cross_street", "2nd_cross_street")
FIELDS = ("start_date", "end_date", *STREETS, "suburb", "ward", "closure_type", "direction",
          "job_description", "period", "start_time", "finish_time", "certificate")
SELECT = ",".join(f"`{field}`" if field[0].isdigit() else field for field in FIELDS)
EXPORT = DATASET + "/exports/json?" + urlencode({"select": SELECT})
NOTICE = ("Planned occupancies only. Dates are inclusive calendar ranges, not confirmation of work "
          "on a particular day. Check the listed period and times. Live road status unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--road", help="Text in the primary road or either cross street")
    p.add_argument("--suburb", help="Exact suburb name")
    p.add_argument("--covering-date", help="Within start and end dates only, YYYY-MM-DD Brisbane time")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    for key in ("road", "suburb"):
        text = getattr(args, key)
        if text is not None:
            if not plain(text):
                p.error("Supply a non-empty " + key)
            setattr(args, key, plain(text))
    if args.covering_date is not None:
        try:
            if date.fromisoformat(args.covering_date).isoformat() != args.covering_date:
                raise ValueError
        except ValueError:
            p.error("Supply a calendar date as YYYY-MM-DD")
    return args


def parse(rows, count, args):
    if not isinstance(rows, list) or type(count) is not int or count < 1 or len(rows) != count:
        raise ValueError("Empty or incomplete road export")
    seen = set()
    matches = []
    for raw in rows:
        row = {key: raw[key] for key in FIELDS}
        if any(not isinstance(v, str) or not v.strip() or "\ufffd" in v for v in row.values()):
            raise ValueError("Missing or invalid occupancy field")
        if row["certificate"] in seen:
            raise ValueError("Duplicate certificate in export")
        seen.add(row["certificate"])
        start, end = row["start_date"], row["end_date"]
        if any(date.fromisoformat(d).isoformat() != d for d in (start, end)) or start > end:
            raise ValueError("Invalid occupancy date range")
        for key in ("start_time", "finish_time"):
            if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d", row[key]):
                raise ValueError("Invalid occupancy time")
        if args.suburb and args.suburb != plain(row["suburb"]):
            continue
        if args.covering_date and not start <= args.covering_date <= end:
            continue
        if args.road:
            hits = [field for field in STREETS if args.road in plain(row[field])]
            if not hits:
                continue
            row["matched_fields"] = hits
        matches.append(row)
    if not matches:
        raise InvalidInput("No matching council records. Check spelling or broaden filters. Live status unknown.")
    return sorted(matches, key=lambda r: (r["start_date"], r["road_primary"], r["certificate"]))


def lookup(args, meta):
    options = dict(allowed_hosts=[HOST], timeout=10, max_bytes=2000000)
    info = nzfetch.fetch_json(DATASET, **options)["metas"]["default"]
    stamp = info["data_processed"]
    updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if updated.tzinfo is None or updated > datetime.now(timezone.utc):
        raise ValueError("Processing time stale, missing timezone or in future")
    meta.update(source_url=EXPORT, latest_data=stamp)
    rows = parse(nzfetch.fetch_json(EXPORT, **options), info["records_count"], args)
    meta.update(retrieved_at=provenance(EXPORT, "Brisbane City Council")["retrieved_at"],
                dataset_count=info["records_count"], total_count=len(rows), paging_finished=True,
                timezone="Australia/Brisbane (AEST, UTC+10)", warning=NOTICE)
    if datetime.now(timezone.utc) - updated > timedelta(hours=72):
        meta["warning"] += " Stale council data. Current occupancies unknown."
    return result_envelope(rows, meta)


def display(out):
    m = out["meta"]
    print(f"Brisbane City Council | {m['total_count']} matches in {m['dataset_count']} rows | {m['timezone']}")
    print(m["warning"])
    for r in out["results"]:
        print(f"{r['road_primary']}, {r['suburb']} | cross streets {r['1st_cross_street']} and "
              f"{r['2nd_cross_street']} | {r['ward']} ward | certificate {r['certificate']}")
        print(f"  {r['start_date']} to {r['end_date']} | {r['period']} {r['start_time']} to {r['finish_time']}")
        print(f"  {r['closure_type']} | {r['direction']} | {r['job_description']}")
    print(f"Processed {m['latest_data']} | retrieved {m['retrieved_at']}\n{m['source_url']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    meta = provenance(DATASET, "Brisbane City Council", licence="CC BY 4.0")
    try:
        out = lookup(arguments(argv), meta)
    except InvalidInput as exc:
        out = error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        out = error_envelope(code, f"Council request failed: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        out = error_envelope(6, f"Invalid road occupancy data: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        display(out)
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
