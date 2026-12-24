#!/usr/bin/env python3
"""Find dog off-leash parks on the City of Sydney map."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "City of Sydney"
HOST = "services1.arcgis.com"
LAYER = "https://services1.arcgis.com/cNVyNtjGVZybOQWZ/arcgis/rest/services/Dog_off_leash_parks/FeatureServer/0"
QUERY = LAYER + "/query?where=1%3D1&"
SOURCE = QUERY + "outFields=*&outSR=4326&f=json"
LICENCE = "City of Sydney, Dog off-leash parks, CC BY 4.0 https://creativecommons.org/licenses/by/4.0/"
NOTE = ("Map records as of the layer edit date. Current access unknown. Times are local to Australia/Sydney. "
        "Points do not show boundaries. Council excludes playgrounds, sports courts and enclosed sports ovals. "
        "Blank exclusions mean unspecified. Check local signs for changes.")
MAP = "https://cityofsydney.maps.arcgis.com/apps/instant/basic/index.html?appid=1d76f50e70524898969d75678c265173"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    data = nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
    if not isinstance(data, dict):
        raise ValueError("Invalid ArcGIS response")
    if "error" in data:
        raise nzfetch.FetchError("ArcGIS reported a service error")
    if data.get("exceededTransferLimit"):
        raise ValueError("ArcGIS response truncated")
    return data


def record(feature):
    a = feature["attributes"]
    for field in ("Street", "Suburb", "Agency", "ParkName", "OffLeashTime", "OffLeashDescription", "ProhibitedAreas"):
        value = a[field]
        if field == "ProhibitedAreas" and value is None:
            continue
        if not isinstance(value, str) or "\ufffd" in value or (not value.strip() and field != "ProhibitedAreas"):
            raise ValueError("Unreadable " + field)
    postcode = a["Postcode"]
    if type(postcode) is not int or not 2000 <= postcode <= 2999:
        raise ValueError("Unreadable postcode")
    lon, lat = feature["geometry"]["x"], feature["geometry"]["y"]
    if not (150 < lon < 152 and -35 < lat < -33):
        raise ValueError("Unexpected Sydney location")
    return dict(id=a["OBJECTID"], park=a["ParkName"], street=a["Street"], suburb=a["Suburb"],
                postcode=postcode, agency=a["Agency"], off_leash_time=a["OffLeashTime"],
                description=a["OffLeashDescription"], prohibited_areas=(a["ProhibitedAreas"] or "").strip() or None,
                longitude=lon, latitude=lat)


def select(data, total, args):
    if (type(total) is not int or total < 1 or data["geometryType"] != "esriGeometryPoint"
            or data["spatialReference"]["wkid"] != 4326 or not isinstance(data["features"], list)
            or len(data["features"]) != total):
        raise ValueError("Unverified park count or coordinates")
    features = data["features"]
    ids = []
    for feature in features:
        a = feature.get("attributes") if isinstance(feature, dict) else None
        ident = a.get("OBJECTID") if isinstance(a, dict) else None
        ids.append(ident if type(ident) is int and ident > 0 else None)
    counts = Counter(ids)
    rows, skipped = [], []
    for pos, (ident, feature) in enumerate(zip(ids, features), 1):
        try:
            if ident is None or counts[ident] != 1:
                raise ValueError("Missing or repeated ID")
            row = record(feature)
        except (ValueError, KeyError, TypeError) as exc:
            skipped.append(dict(position=pos, id=ident, reason=str(exc)))
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
                continue
        if args.find:
            term = args.find.strip().casefold()
            suburb = row["suburb"].casefold()
            alias = term in {"rosebery", "roseberry"} and suburb in {"rosebery", "roseberry"}
            if not (alias or term == str(row["postcode"]) or term in row["park"].casefold() or term in suburb):
                continue
        rows.append(row)
    if not rows:
        if skipped:
            raise ValueError(f"No verified matches with {len(skipped)} unreadable records")
        raise Invalid("No matching parks in the City of Sydney layer")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--find", help="park or suburb substring, or full postcode")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(SOURCE, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.find is not None and not args.find.strip():
            raise Invalid("Supply a park, suburb or postcode")
        stamp = fetch(LAYER + "?f=json")["editingInfo"]["dataLastEditDate"]
        if type(stamp) is not int or not 0 < stamp <= datetime.now(timezone.utc).timestamp() * 1000:
            raise ValueError("Unverified layer edit date")
        edited = datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat().replace("+00:00", "Z")
        total = fetch(QUERY + "returnCountOnly=true&f=json")["count"]
        rows, skipped = select(fetch(SOURCE), total, args)
        meta = provenance(SOURCE, OWNER, licence=LICENCE, latest_data=edited)
        meta.update(total=total, returned=len(rows), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, note=NOTE, map_url=MAP)
        if args.format == "geojson":
            return geojson_envelope([
                dict(type="Feature", properties=r,
                     geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]])) for r in rows
            ], meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"ArcGIS: {exc}", meta,
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, TypeError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify Sydney dog park map: {exc}", meta)


def main(argv):
    data = lookup(argv)
    if "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(LICENCE, SOURCE, MAP, sep="\n")
        print("Layer edited", m["latest_data"], "| retrieved", m["retrieved_at"])
        print(NOTE)
        print(m["returned"], "matches from", m["total"], "mapped parks.")
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print(r["park"], r["street"], r["suburb"], r["postcode"], "|", r["agency"])
            print(" ", r["off_leash_time"], "|", r["description"])
            print("  Exclusions:", r["prohibited_areas"] or "unspecified")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
