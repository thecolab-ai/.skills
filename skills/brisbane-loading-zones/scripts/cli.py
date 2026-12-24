#!/usr/bin/env python3
"""Read Brisbane City Council passenger and commercial loading sign records."""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import re
import unicodedata
import nzfetch
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

BASE = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/"
DATASETS = {"passenger": "two-minute-passenger-loading-zones", "commercial": "commercial-vehicle-loading-zones"}
PUBLISHER = "Brisbane City Council"
LICENCE = "© Brisbane City Council 2025, CC BY 4.0"
AEST = timezone(timedelta(hours=10))
NOTE = ("Indicative sign records only. Mixed signs appear in both datasets. No bay counts, vacancies "
        "or permission to park. Check local signs. Times as printed in Brisbane (AEST, UTC+10). "
        "Blank or incomplete times are unknown.")
FIELDS = {
    "asset_id": "assetid", "street": "street", "suburb": "suburb", "direction": "signdirection",
    "sign_status": "assetlifecycle", "restriction": "parking_restriction_type",
    "days_and_times": "parkingrestrictiondaysandtimes", "additional_text": "parkingrestrictiondescription",
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    return nzfetch.fetch_json(url, allowed_hosts={"data.brisbane.qld.gov.au"}, timeout=18, max_bytes=5000000)


def sign(row, kind):
    item = {}
    for key, column in FIELDS.items():
        value = row[column]
        if key in ("additional_text", "days_and_times") and (value is None or value == ""):
            item[key] = None
        elif isinstance(value, str) and value.strip() and "\ufffd" not in value:
            item[key] = value.strip()
        else:
            raise ValueError(f"Missing or invalid {column}")
    if (row["signcategory"] != "Loading Zones" or item["restriction"] != row["parkingrestrictiontype"]
            or kind not in item["restriction"].casefold()):
        raise ValueError("Inconsistent restriction labels")
    for key in ("signtemporary", "relatedsigns", "multisignsegment"):
        if type(row[key]) is not int or row[key] not in (0, 1):
            raise ValueError(f"Invalid {key}")
        item[key] = row[key]
    lon, lat = row["longitude"], row["latitude"]
    if (not (152 < lon < 154 and -28.5 < lat < -26.5)
            or abs(row["geo_point_2d"]["lon"] - lon) > 0.000001
            or abs(row["geo_point_2d"]["lat"] - lat) > 0.000001):
        raise ValueError("Invalid or conflicting Brisbane coordinates")
    return dict(item, longitude=lon, latitude=lat)


def select(rows, count, args):
    if not isinstance(rows, list) or not rows or len(rows) != count:
        raise ValueError("Empty or incomplete sign export")
    ids = Counter(r["assetid"].strip() for r in rows if isinstance(r, dict) and isinstance(r.get("assetid"), str))
    matches, skipped = [], []
    for pos, row in enumerate(rows, 1):
        try:
            item = sign(row, args.kind)
            if ids[item["asset_id"]] != 1:
                raise ValueError("Repeated sign asset")
        except (KeyError, ValueError, TypeError) as exc:
            ident = row.get("assetid") if isinstance(row, dict) else None
            skipped.append(dict(row=pos, asset_id=ident if isinstance(ident, str) else None, reason=str(exc)))
            continue
        if args.street and plain(args.street) not in plain(item["street"]):
            continue
        if args.suburb and plain(args.suburb) != plain(item["suburb"]):
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= item["longitude"] <= east and south <= item["latitude"] <= north):
                continue
        matches.append(item)
    if not matches:
        if skipped:
            raise ValueError("No verifiable matches in incomplete sign data")
        raise Invalid("No matching signs in this council dataset")
    return sorted(matches, key=lambda x: (x["suburb"], x["street"], x["asset_id"])), skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=DATASETS)
    parser.add_argument("--street", help="Part of the street name")
    parser.add_argument("--suburb", help="Exact suburb name")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    url = BASE
    try:
        args = parser.parse_args(argv)
        dataset = DATASETS[args.kind]
        url += dataset
        if any(s is not None and not plain(s) for s in (args.street, args.suburb)):
            raise Invalid("Supply non-blank filters or omit them")
        data = fetch(url)
        info, custom = data["metas"]["default"], data["metas"]["custom"]
        count = info["records_count"]
        if (data["dataset_id"] != dataset or info["publisher"] != PUBLISHER or type(count) is not int
                or info["license"] != "CC BY 4.0" or info["attributions"] != ["© Brisbane City Council 2025"]):
            raise ValueError("Unexpected dataset, attribution or record count")
        updated = date.fromisoformat(custom["last-updated-custom"])
        due = date.fromisoformat(custom["update-due-custom"])
        today = datetime.now(AEST).date()
        if updated > today or due < updated:
            raise ValueError(f"Stale or unexpected monthly snapshot (updated {updated}, due {due})")
        export = url + "/exports/json?limit=-1"
        matches, skipped = select(fetch(export), count, args)
        meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=updated.isoformat())
        meta.update(export_url=export, update_due=due.isoformat(), kind=args.kind, total=count,
                    returned=len(matches), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, warning=NOTE)
        if today > due or (due - updated).days > 45:
            meta["warning"] += " Stale council snapshot. Current restrictions unknown."
        if args.format == "geojson":
            return geojson_envelope([dict(type="Feature", properties=s, geometry=dict(
                type="Point", coordinates=[s["longitude"], s["latitude"]])) for s in matches], meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, PUBLISHER, licence=LICENCE), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        code, message = 6, f"Cannot verify loading signs: {exc}"
    return error_envelope(code, message, provenance(url, PUBLISHER, licence=LICENCE))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if any(a in ("--json", "--format") or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(LICENCE, m["source_url"])
        print("Updated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "signs.", m["warning"])
        for gap in m["skipped"]:
            print("Partial. Skipped row", gap["row"], gap["asset_id"], gap["reason"])
        for s in data["results"]:
            print(s["street"], s["suburb"], s["asset_id"], s["sign_status"], s["direction"], sep=" | ")
            print(s["restriction"], s["days_and_times"] or "times unknown", s["additional_text"] or "additional text unknown", sep=" | ")
            print("Latitude", s["latitude"], "longitude", s["longitude"], "temporary flag", s["signtemporary"],
                  "related signs", s["relatedsigns"], "multi-sign segment", s["multisignsegment"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
