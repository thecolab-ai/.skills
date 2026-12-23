#!/usr/bin/env python3
"""Read Brisbane parking meter zone schedules, restrictions and published tariffs."""
import argparse
import json
import math
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Brisbane City Council"
HOST = "data.brisbane.qld.gov.au"
DATASET = "brisbane-parking-meters"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/{DATASET}"
SCOPE = ("Rate fields can conflict with operating hours. Null means unknown. "
         "No live vacancies, fee calculation or permission to park.")
UNITS = ("AEST (UTC+10). AUD/hour for weekday, after-hours/weekend and motorcycle rates. "
         "Cap in AUD. Stay in hours or source notation.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--street", help="exact council street label, e.g. ANN ST")
    parser.add_argument("--suburb", help="exact suburb, e.g. Brisbane City")
    parser.add_argument("--meter", help="meter number")
    parser.add_argument("--zone", help="seven-digit mobile payment zone")
    parser.add_argument("--limit", type=int, default=20, help="1–1000 meters")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 1000:
        raise InputError("use a limit of 1–1000")
    if any(v is not None and not v.strip() for v in (args.street, args.suburb)):
        raise InputError("filters cannot be blank")
    if args.zone is not None and not re.fullmatch("[0-9]{7}", args.zone):
        raise InputError("use the seven-digit mobile zone")
    if args.meter is not None and not re.fullmatch("[0-9]+", args.meter):
        raise InputError("use a numeric meter number")
    return args


def record(item):
    row = {}
    for key in ("meter_no", "street", "suburb", "category", "max_stay_hrs", "operational_time",
                "operational_day", "tar_zone", "mobile_zone", "loc_desc", "restrictions", "max_cap_chg"):
        value = item[key]
        if value is None and key in ("loc_desc", "restrictions", "max_cap_chg"):
            row[key] = None
        elif isinstance(value, str) and value.strip():
            row[key] = value.strip()
        else:
            raise ValueError(f"invalid {key}")
    if not re.fullmatch("[0-9]+", row["meter_no"]) or not re.fullmatch("[0-9]{7}", row["mobile_zone"]):
        raise ValueError("invalid meter or zone")
    for key in ("tar_rate_weekday", "tar_rate_ah_we", "mc_rate"):
        rate = item[key]
        if isinstance(rate, str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", rate):
            rate = float(rate)
        if rate is not None and (type(rate) not in (int, float) or not math.isfinite(rate) or rate < 0):
            raise ValueError("invalid tariff")
        row[key] = rate
    x, y = item["longitude"], item["latitude"]
    if any(type(n) not in (float, int) for n in (x, y)) or not (152 <= x <= 154 and -28 <= y <= -27):
        raise ValueError("invalid Brisbane meter point")
    return row | {"point": [x, y]}


def matches(row, args):
    for field, query in (("meter_no", args.meter), ("street", args.street),
                         ("suburb", args.suburb), ("mobile_zone", args.zone)):
        if query and query.strip().casefold() != row[field].casefold():
            return False
    if args.bbox:
        w, s, e, n = args.bbox
        return w <= row["point"][0] <= e and s <= row["point"][1] <= n
    return True


def search(args):
    opts = dict(allowed_hosts={HOST}, timeout=15, max_bytes=3_000_000)
    catalogue = nzfetch.fetch_json(URL, **opts)
    info = catalogue["metas"]["default"]
    if catalogue["dataset_id"] != DATASET or info["publisher"] != OWNER or info["license"] != "CC BY 4.0":
        raise ValueError("unexpected meter catalogue or licence")
    processed = datetime.fromisoformat(info["data_processed"].replace("Z", "+00:00"))
    if processed.tzinfo is None:
        raise ValueError("unknown directory processing offset")
    age = datetime.now(timezone.utc) - processed
    if age < -timedelta(minutes=5):
        raise ValueError("future directory processing date")
    scope = ("Directory processed over 30 days ago. " if age > timedelta(days=30) else "") + SCOPE
    data = nzfetch.fetch_json(URL + "/exports/json", **opts)
    if (not isinstance(data, list) or not data or type(info["records_count"]) is not int
            or len(data) != info["records_count"]):
        raise ValueError("empty or incomplete meter export")
    rows = [record(item) for item in data]
    if len({r["meter_no"] for r in rows}) != len(rows):
        raise ValueError("duplicate meter number")
    found = sorted((r for r in rows if matches(r, args)), key=lambda r: int(r["meter_no"]))
    if not found:
        raise InputError("No matching meter. Use exact council street labels, e.g. ANN ST.")
    meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=processed.astimezone(timezone.utc).isoformat())
    meta.update(source_count=len(data), paging_complete=True, scope=scope, units=UNITS, total_matches=len(found),
                returned=min(args.limit, len(found)), truncated=args.limit < len(found))
    page = found[:args.limit]
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", id=r["meter_no"], properties=r,
                                      geometry=dict(type="Point", coordinates=r["point"])) for r in page], meta)
    return result_envelope(page, meta)


def display(result):
    m = result["meta"]
    print(f"{OWNER} · CC BY 4.0 · {URL}")
    print(f"Directory processed {m['latest_data']} · retrieved {m['retrieved_at']}")
    print(f"{m['returned']} of {m['total_matches']} matches. Full export read. {m['scope']}")
    print(UNITS)
    for row in result["results"]:
        r = {k: v if v is not None else "unknown" for k, v in row.items()}
        print("Meter {meter_no} · mobile zone {mobile_zone} · {street}, {suburb} · {category}".format(**r))
        print("  {loc_desc} · {operational_day} {operational_time} · max stay {max_stay_hrs}".format(**r))
        print("  Restrictions: {restrictions} · {tar_zone}".format(**r))
        print("  Weekday {tar_rate_weekday} · after-hours/weekend {tar_rate_ah_we} · "
              "motorcycle {mc_rate} · cap {max_cap_chg}".format(**r))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = any(v in ("--json", "--format") or v.startswith("--format=") for v in argv)
    retry = None
    try:
        result = search(arguments(argv))
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        message, retry = f"Brisbane meter request failed: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, RecursionError, AttributeError, OverflowError) as exc:
        code, message = 6, f"invalid Brisbane meter response: {exc}"
    else:
        if machine:
            print(json.dumps(result, ensure_ascii=False))
        else:
            display(result)
        return 0
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
