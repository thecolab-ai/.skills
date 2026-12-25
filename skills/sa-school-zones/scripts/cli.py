#!/usr/bin/env python3
"""Look up visible South Australian school zone polygons at a WGS84 point."""
import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import sys
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

HOST = "lsa.geohub.sa.gov.au"
SERVICE = f"https://{HOST}/server/rest/services/Hosted/FindASchool19/FeatureServer"
FINDER = ("https://www.education.sa.gov.au/parents-and-families/enrol-school-or-preschool/"
          "find-a-school-zone-or-preschool-catchment-area")
PUBLISHER = "Department for Education, Government of South Australia"
LICENCE = "© Government of South Australia. Attribution required. Specific terms may apply."
NOTICE = ("Visible map polygons only. Publication date unknown. Boundary points may intersect multiple "
          "zones. Bus routes, site operations, eligibility and places are unknown. Check the official finder.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    data = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True))
    if not isinstance(data, dict):
        raise ValueError("Unexpected map response")
    if "error" in data:
        raise nzfetch.FetchError("ArcGIS service error")
    return data


def layer_id(data, name):
    layers = data.get("layers")
    if not isinstance(layers, list):
        raise ValueError("Missing zone layer list")
    matches = [r for r in layers if isinstance(r, dict) and r.get("name") == name]
    if (len(matches) != 1 or matches[0].get("geometryType") != "esriGeometryPolygon"
            or type(matches[0].get("id")) is not int or matches[0]["id"] < 0):
        raise ValueError("Missing or ambiguous polygon layer for this year and level")
    return matches[0]["id"]


def positive(value):
    return type(value) is int and value > 0


def parse(data, count, level):
    features = data.get("features")
    if (not isinstance(features, list) or type(count) is not int or len(features) != count
            or data.get("exceededTransferLimit") is not False or data.get("objectIdFieldName") != "objectid"
            or not isinstance(data.get("fields"), list)):
        raise ValueError("Missing or truncated zone response")
    fields = {r["name"] for r in data["fields"] if isinstance(r, dict) and isinstance(r.get("name"), str)}
    labels = {"name": "name", "catchment_name": "catchment"} if level == "preschool" else {"school": "name"}
    required = {"objectid", "org_num", "is_visible_fas", *labels}
    if level.isdigit():
        required.add("schoolzone")
    if not required <= fields:
        raise ValueError("Changed zone fields")
    rows = [r.get("attributes") if isinstance(r, dict) else None for r in features]
    ids = Counter(r["objectid"] for r in rows if isinstance(r, dict) and positive(r.get("objectid")))
    results, skipped = [], []
    for index, row in enumerate(rows, 1):
        row = row if isinstance(row, dict) else {}
        oid = row.get("objectid")
        if (not positive(oid) or ids[oid] != 1 or not positive(row.get("org_num"))
                or not positive(row.get("is_visible_fas")) or row["is_visible_fas"] != 1
                or (level.isdigit() and row.get("schoolzone") != "Y")
                or any(not isinstance(row.get(k), str) or not row[k].strip() or "\ufffd" in row[k]
                       for k in labels)):
            skipped.append({"row": index, "object_id": oid if positive(oid) else None})
            continue
        results.append({"object_id": oid, "org_num": row["org_num"],
                        **{label: row[key] for key, label in labels.items()}})
    return results, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", choices=("2026", "2027"), required=True)
    parser.add_argument("--level", choices=("preschool", "primary", "7", "8", "9", "10", "11", "12"), required=True)
    parser.add_argument("--lat", required=True, type=float, help="latitude in decimal degrees")
    parser.add_argument("--lon", required=True, type=float, help="longitude in decimal degrees")
    parser.add_argument("--json", action="store_true")
    url = SERVICE
    try:
        args = parser.parse_args(argv)
        if not (-39 <= args.lat <= -25 and 128 <= args.lon <= 142):
            raise Invalid("Expected WGS84 coordinates near South Australia")
        year, level = args.year, args.level
        if not 0 <= int(year) - datetime.now(ZoneInfo("Australia/Adelaide")).year <= 1:
            raise Invalid("Only current and next enrolment years are supported")
        name = {"preschool": f"PreschoolCatchments{year}EY", "primary": f"PrimarySchoolZones{year}EY"}.get(
            level, f"HighSchoolZones{year}EY{level}")
        layer = layer_id(fetch(SERVICE + "?f=json"), name)
        url = f"{SERVICE}/{layer}"
        query = url + "/query?" + urlencode({
            "geometry": f"{args.lon},{args.lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects", "where": "is_visible_fas=1", "f": "json"})
        count = fetch(query + "&returnCountOnly=true").get("count")
        results, skipped = parse(fetch(query + "&outFields=*&returnGeometry=false"), count, level)
        meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=year)
        meta.update(finder_url=FINDER, layer=name, level=level, enrolment_year=year,
                    total=count, returned=len(results), skipped_count=len(skipped), skipped=skipped,
                    partial=bool(skipped), paging_complete=True, notice=NOTICE)
        if not count:
            meta["notice"] += " No visible polygon intersects this point. Local school unknown."
        elif not results:
            return error_envelope(6, "No readable zone records", meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, PUBLISHER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Adelaide time zone", provenance(url, PUBLISHER))
    except nzfetch.FetchError as exc:
        code = 6 if isinstance(exc, nzfetch.UnexpectedReply) else 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, "Map service blocked or unavailable" if code != 6 else "Invalid map response",
                              provenance(url, PUBLISHER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), provenance(url, PUBLISHER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
        if "total" in m:
            print(m["layer"], m["retrieved_at"], "total", m["total"], "skipped", m["skipped"], file=sys.stderr)
    else:
        print("{publisher}\n{licence}\n{source_url}\n{finder_url}".format(**m))
        print("{layer} | retrieved {retrieved_at} | {returned} of {total} intersecting polygons".format(**m))
        print(m["notice"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped"])
        for row in data["results"]:
            print(row["org_num"], row["name"], row.get("catchment", ""), sep=" | " if "catchment" in row else " ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
