#!/usr/bin/env python3
"""Read Melbourne urban forest records by exact asset ID or WGS84 map box."""
import argparse
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope, add_spatial_arguments, geojson_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

DATASET = "trees-with-species-and-dimensions-urban-forest"
HOST = "data.melbourne.vic.gov.au"
API = f"https://{HOST}/api/explore/v2.1/catalog/datasets/{DATASET}"
URL = f"https://{HOST}/explore/dataset/{DATASET}/"
OWNER = "City of Melbourne"
FIELDS = ("com_id", "common_name", "scientific_name", "genus", "family", "precinct", "located_in",
          "year_planted", "date_planted", "geolocation")
NOTE = ("Inventory only. Presence and condition today unknown. Before 2003 the planting fields "
        "indicate inventory entry. Later dates are reported values, not verified planting events.")
LIMIT = 100
MAX_ROWS = 500


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    data = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts=[HOST], timeout=12, max_bytes=500_000, same_page=True))
    if isinstance(data, dict) and ("error" in data or "error_code" in data):
        raise ValueError("the source reported an error")
    return data


def inventory(today):
    about = fetch(API)
    info = about["metas"]["default"]
    licence = urlsplit(info["license_url"])
    if (about["dataset_id"] != DATASET or not set(FIELDS).issubset(x["name"] for x in about["fields"])
            or (licence.scheme, licence.netloc, licence.path) != ("https", "creativecommons.org", "/licenses/by/4.0/legalcode")):
        raise ValueError("Check catalogue, licence or fields")
    stamp = datetime.fromisoformat(info["data_processed"].replace("Z", "+00:00"))
    if stamp.utcoffset() is None or stamp.date() > today or type(info["records_count"]) is not int or info["records_count"] < 0:
        raise ValueError("Unverified inventory date or count")
    warning = NOTE
    if today - stamp.date() > timedelta(days=62):
        warning += " Possibly stale. Processing date over 62 days old."
    return stamp, warning, info["records_count"]


def pages(where):
    total = None
    records = []
    while total is None or len(records) < total:
        query = urlencode(dict(select=",".join(FIELDS), where=where, order_by="com_id",
                               limit=LIMIT, offset=len(records)))
        page = fetch(API + "/records?" + query)
        count = page["total_count"]
        if type(count) is not int or count < 0 or (total is not None and count != total):
            raise ValueError("Invalid or changing match count")
        total = count
        if total > MAX_ROWS:
            raise Invalid(f"{total} matches exceed {MAX_ROWS}. Use a smaller box.")
        batch = page["results"]
        if not isinstance(batch, list) or len(batch) != min(LIMIT, total - len(records)):
            raise ValueError("Truncated or inconsistent inventory page")
        records.extend(batch)
    return records


def tree(row, processed, bbox, asset):
    if not isinstance(row, dict) or set(row) != set(FIELDS):
        raise ValueError("Changed fields")
    for field in FIELDS[:-1]:
        if row[field] is not None and not isinstance(row[field], str):
            raise ValueError(f"Unexpected {field}")
    if not row["com_id"] or not (row["scientific_name"] or row["common_name"]):
        raise ValueError("Missing tree ID or names")
    if asset and row["com_id"] != asset:
        raise ValueError("Wrong ID")
    point = row["geolocation"]
    if point is not None or bbox:
        if not isinstance(point, dict) or any(type(point.get(k)) not in (int, float) for k in ("lon", "lat")):
            raise ValueError("Missing coordinates")
        west, south, east, north = bbox or (-180, -90, 180, 90)
        if not (west <= point["lon"] <= east and south <= point["lat"] <= north):
            raise ValueError("Coordinates outside bounds")
    planted = date.fromisoformat(row["date_planted"]) if row["date_planted"] else None
    year = row["year_planted"]
    notes = []
    if year and not re.fullmatch(r"[0-9]{4}", year):
        raise ValueError("Unexpected year field")
    if planted and year and planted.year != int(year):
        notes.append("Recorded planting year and date disagree.")
    if (planted and planted.year < 2003) or (year and int(year) < 2003):
        notes.append("Pre-2003 inventory date. Actual planting date unknown.")
    if (planted and planted > processed) or (year and int(year) > processed.year):
        notes.append("Recorded date after inventory processing. Planting unconfirmed.")
    return dict(row, warnings=notes)


def feature(row):
    point = row["geolocation"]
    geometry = dict(type="Point", coordinates=[point["lon"], point["lat"]]) if point else None
    return dict(type="Feature", geometry=geometry, properties={k: v for k, v in row.items() if k != "geolocation"})


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--id", help="Exact numeric City of Melbourne asset ID")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(URL, OWNER)
    try:
        args = parser.parse_args(argv)
        if (args.id is None) == (args.bbox is None):
            raise Invalid("Supply either --id or --bbox")
        if args.bbox:
            w, s, e, n = args.bbox
            where = f"in_bbox(geolocation,{s},{w},{n},{e})"
        elif not re.fullmatch(r"[0-9]{1,20}", args.id):
            raise Invalid("Supply a numeric tree ID")
        else:
            where = f'com_id="{args.id}"'
        stamp, warning, listed = inventory(datetime.now(timezone.utc).date())
        records = pages(where)
        if len(records) > listed:
            raise ValueError("More matches than the inventory lists")
        rows, skipped, seen = [], [], set()
        for i, record in enumerate(records, 1):
            try:
                entry = tree(record, stamp.date(), args.bbox, args.id)
                if entry["com_id"] in seen:
                    raise ValueError("Duplicate tree ID")
                seen.add(entry["com_id"])
                rows.append(entry)
            except ValueError as exc:
                ident = record.get("com_id") if isinstance(record, dict) else None
                skipped.append(dict(position=i, com_id=ident, reason=str(exc)))
        meta = dict(provenance(URL, OWNER, licence="CC BY 4.0", latest_data=stamp.isoformat()),
                    api=API, warning=warning, total=len(records), returned=len(rows), partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, paging_complete=True)
        if not records:
            meta["warning"] += " No inventory match. Tree presence unknown."
        elif not rows:
            return error_envelope(6, "No verifiable records", meta)
        if args.format == "geojson":
            return geojson_envelope([feature(r) for r in rows], meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify inventory ({exc})", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv):
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
    else:
        print(f"{m['returned']} of {m['total']} matches | processed {m['latest_data']}")
        print(m["warning"])
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], m["skipped"])
        for r in doc["results"]:
            print(*(r[k] or "unknown" for k in FIELDS[:7]), sep=" | ")
            print("  Recorded year and date", r["year_planted"] or "unknown", r["date_planted"] or "unknown",
                  "WGS84", r["geolocation"] or "unknown", *r["warnings"])
        print(OWNER, URL, "retrieved", m["retrieved_at"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
