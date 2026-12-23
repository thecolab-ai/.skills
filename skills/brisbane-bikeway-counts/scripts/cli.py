#!/usr/bin/env python3
"""Read daily automatic bikeway counts in Brisbane City Council survey tables."""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Brisbane City Council"
HOST = "data.brisbane.qld.gov.au"
URL = f"https://{HOST}/api/explore/v2.1/catalog/datasets/bikeway-counts"
SITES = URL + "-counter-locations"
AEST = timezone(timedelta(hours=10))
SCOPE = ("Historical daily counts only. Coverage within the day unknown. "
         "Null means no value. Absent modes have no column for that counter.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--date", help="YYYY-MM-DD, default most recent survey date")
    parser.add_argument("--place", help="substring of site name")
    parser.add_argument("--site", help="exact source site ID")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    args = parser.parse_args(argv)
    if args.date is not None:
        try:
            if date.fromisoformat(args.date).isoformat() != args.date:
                raise ValueError
        except ValueError:
            raise InputError("use a valid date YYYY-MM-DD") from None
    if any(v is not None and not v.strip() for v in (args.place, args.site)):
        raise InputError("filters cannot be blank")
    return args


def get(url, **params):
    if params:
        url += "/records?" + urlencode(params)
    data = nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=12, max_bytes=500_000)
    if not isinstance(data, dict) or "error" in data:
        raise ValueError("unusable council response")
    if params:
        rows, total = data["results"], data["total_count"]
        if type(total) is not int or total < 0 or not isinstance(rows, list) or len(rows) != min(total, params["limit"]):
            raise ValueError("inconsistent record count")
    return data


def schema():
    meta = get(URL)
    if meta["dataset_id"] != "bikeway-counts" or not isinstance(meta["fields"], list):
        raise ValueError("unexpected survey table")
    fields = {}
    for field in meta["fields"]:
        name = field["name"]
        if name == "date" and field["type"] == "date":
            continue
        match = re.fullmatch(r"([a-z][0-9]+[a-z]?)_(cyclist|pedestrian|scooter)", name)
        if not match or name in fields or field["type"] != "int":
            raise ValueError("unexpected count field")
        fields[name] = (match[1].upper(), match[2])
    if not fields:
        raise ValueError("no counter columns")
    return fields


def directory():
    data = get(SITES, select="site_id,site_name,type,latitude,longitude", where="type='Automatic'", limit=100)
    if not data["results"] or data["total_count"] > 100:
        raise ValueError("empty or incomplete automatic site directory")
    sites = {}
    for s in data["results"]:
        key, name = s["site_id"], s["site_name"]
        if (s["type"] != "Automatic" or key in sites or not re.fullmatch("[A-Z][0-9]+[A-Z]?", key)
                or not isinstance(name, str) or not name.strip()):
            raise ValueError("invalid or duplicate counter")
        x, y = s["longitude"], s["latitude"]
        if any(type(n) not in (int, float) for n in (x, y)) or not (152 < x < 154 and -28 < y < -27):
            raise ValueError("invalid counter coordinates")
        sites[key] = dict(site_id=key, site_name=name, point=[x, y], counts={})
    return sites


def matches(row, args):
    if args.site and args.site.strip().upper() != row["site_id"]:
        return False
    if args.place and args.place.strip().casefold() not in row["site_name"].casefold():
        return False
    if args.bbox:
        w, s, e, n = args.bbox
        return w <= row["point"][0] <= e and s <= row["point"][1] <= n
    return True


def search(args):
    fields = schema()
    sites = directory()
    filters = {"where": f"date = date'{args.date}'"} if args.date else {}
    data = get(URL, order_by="date DESC", limit=2, **filters)
    rows = data["results"]
    if not rows:
        if args.date:
            raise InputError("No automatic survey row for that date")
        raise ValueError("empty survey")
    row = rows[0]
    day = date.fromisoformat(row["date"])
    if (day > datetime.now(AEST).date() or (args.date and (len(rows) != 1 or args.date != row["date"]))
            or (len(rows) == 2 and date.fromisoformat(rows[1]["date"]) >= day)):
        raise ValueError("unexpected or repeated survey date")
    if set(row) != set(fields) | {"date"}:
        raise ValueError("survey fields differ from catalogue")
    for field, (key, mode) in fields.items():
        value = row[field]
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError("invalid count")
        sites[key]["counts"][mode] = value
    available = [s for s in sites.values() if s["counts"]]
    result = sorted((s for s in available if matches(s, args)), key=lambda s: s["site_id"])
    if not result:
        raise InputError("No matching automatic counter with a survey column")
    meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=day.isoformat())
    meta.update(directory_url=SITES, scope=SCOPE, time_zone="AEST (UTC+10)", survey_date=day.isoformat(),
                counters_in_table=len(available), directory_only=len(sites) - len(available),
                total_matches=len(result), returned=len(result), paging_complete=True,
                missing_values=sum(v is None for s in result for v in s["counts"].values()))
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", id=r["site_id"], properties=r,
                                      geometry=dict(type="Point", coordinates=r["point"])) for r in result], meta)
    return result_envelope(result, meta)


def display(result):
    m = result["meta"]
    print(f"{OWNER} · CC BY 4.0 · {URL} · retrieved {m['retrieved_at']}")
    print(f"{m['survey_date']} AEST · all {m['returned']} matches from {m['counters_in_table']} counters. {SCOPE}")
    print(f"{m['directory_only']} directory entries without survey columns. {m['missing_values']} missing values in matches.")
    for r in result["results"]:
        values = [f"{k} {v if v is not None else 'unknown'}" for k, v in r["counts"].items()]
        print(r["site_id"], r["site_name"], "·", ", ".join(values))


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
        message, retry = f"Brisbane bikeway request failed: {exc}", exc.retry_after
    except (ValueError, KeyError, TypeError, RecursionError, AttributeError, OverflowError) as exc:
        code, message = 6, f"invalid Brisbane bikeway response: {exc}"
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
