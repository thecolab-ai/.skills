#!/usr/bin/env python3
"""Find cases on the Queensland public crocodile sightings dashboard."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

LAYER = "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/QWise/CrocodileSightingsPublicView/FeatureServer/0"
COUNT = LAYER + "/query?where=1%3D1&returnCountOnly=true&f=json"
FIELDS = ["what_was_observed", "sighttime", "species", "sightingid", "lga", "publicstatus"]
QUERY = LAYER + "/query?where=1%3D1&outFields=" + ",".join(FIELDS) + "&returnGeometry=true&outSR=4326&f=json"
OWNER = "Queensland Government, QWildlife"
CREDIT = "© State of Queensland (Department of Environment and Science) 2022"
AEST = timezone(timedelta(hours=10))
NOTICE = ("Public cases only. Reports can be delayed, concern tracks or refer to the same animal. "
          "Older cases may remain listed. Status update times and feed currency unknown. "
          "Never infer safety, animal counts or current whereabouts.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    data = nzfetch.fetch_json(url, allowed_hosts={"spatial-gis.information.qld.gov.au"},
                              timeout=16, max_bytes=1500000)
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit", False) is not False:
        raise ValueError("Unavailable or truncated public case layer")
    return data


def label(value):
    if not isinstance(value, str) or "\ufffd" in value or "<" in value:
        raise ValueError("Unexpected case field")
    return value.strip()


def parse(data, count, now):
    if (data["geometryType"] != "esriGeometryPoint" or data["spatialReference"]["wkid"] != 4326
            or not isinstance(data["features"], list) or len(data["features"]) != count
            or any(key in data for key in ("next", "nextPage", "nextRecord"))):
        raise ValueError("Wrong reference system, paged layer or changed case count")
    schema = {f["name"]: f["type"] for f in data["fields"]}
    if schema != {k: "esriFieldTypeDate" if k == "sighttime" else "esriFieldTypeString" for k in FIELDS}:
        raise ValueError("Changed case fields")
    cases = {}
    for feature in data["features"]:
        a = feature["attributes"]
        point = feature["geometry"]
        lon, lat = point["x"], point["y"]
        if (type(lon) not in (int, float) or type(lat) not in (int, float)
                or not (137 <= lon <= 155 and -30 <= lat <= -9)):
            raise ValueError("Invalid Queensland map point")
        case = label(a["sightingid"])
        lga, status = label(a["lga"]), label(a["publicstatus"])
        if not case or case.casefold() in cases or not lga or not status or type(a["sighttime"]) is not int:
            raise ValueError("Missing or duplicate case ID, LGA, status or date")
        observed = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=a["sighttime"])
        if observed > now:
            raise ValueError("Future sighting date")
        species = label(a["species"]) if a["species"] is not None else None
        observation = label(a["what_was_observed"])
        # Return only structured observation labels. Exclude free-form accounts.
        if not re.fullmatch(r"(?:Crocodile|Tracks|Slide)(?:,(?:Crocodile|Tracks|Slide))*", observation):
            observation = None
        cases[case.casefold()] = dict(sighting_id=case, lga=lga, public_status=status, species=species or None,
                                      observation=observation, sighted_at=observed.astimezone(AEST).isoformat(),
                                      over_30_days_old=now - observed > timedelta(days=30),
                                      longitude=lon, latitude=lat)
    return sorted(cases.values(), key=lambda r: r["sighted_at"], reverse=True)


def lookup(args):
    if any(v is not None and not v.strip() for v in (args.lga, args.status, args.id)):
        raise Invalid("Supply nonempty filters")
    count = fetch(COUNT)["count"]
    if type(count) is not int or not 1 <= count <= 2000:
        raise ValueError("Empty or oversized case collection. Coverage unknown.")
    rows = parse(fetch(QUERY), count, datetime.now(timezone.utc))
    selected = []
    for r in rows:
        if args.lga and args.lga.strip().casefold() not in r["lga"].casefold():
            continue
        if args.status and args.status.strip().casefold() != r["public_status"].casefold():
            continue
        if args.id and args.id.strip().casefold() != r["sighting_id"].casefold():
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= r["longitude"] <= east and south <= r["latitude"] <= north):
                continue
        selected.append(r)
    if not selected:
        raise Invalid("No matching case in the public layer. No safety inference possible.")
    meta = provenance(QUERY, OWNER, licence=CREDIT, latest_data=selected[0]["sighted_at"])
    meta.update(total=count, returned=len(selected), paging_complete=True, partial=True, warning=NOTICE,
                date_basis="Sighting time AEST (UTC+10)", coordinate_system="WGS84 decimal degrees",
                over_30_days_old=sum(r["over_30_days_old"] for r in selected))
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r, "geometry": {
            "type": "Point", "coordinates": [r["longitude"], r["latitude"]]}} for r in selected], meta)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--lga", help="part of local government area")
    parser.add_argument("--status", help="exact public status")
    parser.add_argument("--id", help="exact sighting ID")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv)
    try:
        data = lookup(parser.parse_args(argv))
    except (KeyError, ValueError, TypeError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify crocodile cases: "}.get(code, "")
        data = error_envelope(code, prefix + str(exc), provenance(LAYER, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"{m['returned']} of {m['total']} cases | {m['date_basis']} | retrieved {m['retrieved_at']}")
        print(NOTICE, CREDIT, LAYER, sep="\n")
        for r in data["results"]:
            age = " (over 30 days old)" if r["over_30_days_old"] else ""
            print(r["sighted_at"] + age, r["sighting_id"], r["lga"], r["public_status"],
                  r["species"] or "species unknown", r["observation"] or "observation unclassified",
                  f"WGS84 lon {r['longitude']} lat {r['latitude']}", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
