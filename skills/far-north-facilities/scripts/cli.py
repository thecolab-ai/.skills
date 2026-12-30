#!/usr/bin/env python3
"""Find amenities on Far North District Council's public facilities map."""
import re
import html
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

LAYER = "https://services5.arcgis.com/H4FlrMy6xTBd6Ywx/arcgis/rest/services/DistrictFacilities_FNDC_public/FeatureServer/0"
ITEM = "45435b258c0f43cf8f8eb83385595e9f"
KINDS = {"ramp": "Boat Ramp", "jetty": "Wharf or Jetty", "toilet": "Public Toilets",
         "park": "Park", "playground": "Playground", "dump": "RV Dump Site",
         "fountain": "Drinking Fountain", "bbq": "Barbeque"}
FIELDS = "OBJECTID,system_name,category,location,fndc_ward,status,data_status,asset_sub_type"


def check_url(url, final):
    # Keep duplicate parameters, but allow reordering and equivalent encodings.
    def endpoint(value):
        parts = urlsplit(value)
        return (parts.scheme, parts.netloc.lower().removesuffix(":443"), parts.path.removesuffix("/"),
                sorted(parse_qsl(parts.query, keep_blank_values=True)))

    if endpoint(url) != endpoint(final):
        raise ValueError("Redirect changed the source or query")


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **options)
    check_url(url, final)
    return json.loads(body)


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


def get(path="", **params):
    url = LAYER + path + "?" + urlencode({"f": "json", **params})
    data = fetch_json(url, timeout=15, allowed_hosts={"services5.arcgis.com"}, max_bytes=2_000_000)
    if not isinstance(data, dict) or "next" in data or "nextRecord" in data:
        raise ValueError
    if "error" in data:
        code = data["error"]["code"]
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked("Access refused")
        if isinstance(code, int) and code >= 500:
            raise nzfetch.FetchError("Service unavailable")
        raise ValueError
    return data


def record(feature, categories):
    data, point = feature["attributes"], feature["geometry"]
    x, y = point["x"], point["y"]
    if (type(x) not in (int, float) or type(y) not in (int, float)
            or not (172 < x < 175 and -36 < y < -34)):
        raise ValueError
    if (data["data_status"] != "Public" or data["category"] not in categories
            or type(data["OBJECTID"]) is not int):
        raise ValueError
    for field in ("system_name", "location", "fndc_ward", "status"):
        value = data[field]
        if value is not None and (not isinstance(value, str) or not value.strip() or "�" in value):
            raise ValueError
    subtype = data.get("asset_sub_type")
    if not isinstance(subtype, str) or not subtype.strip() or "�" in subtype:
        subtype = None
    return {"id": data["OBJECTID"], "category": data["category"], "name": data["system_name"],
            "location": data["location"], "ward": data["fndc_ward"], "asset_status": data["status"],
            "asset_sub_type": subtype, "lon": x, "lat": y}


def empty_page(page):
    # Empty ArcGIS pages may retain their normal schema or only ID metadata.
    if page.get("features") != [] or page.get("exceededTransferLimit", False) is not False:
        return False
    fields = set(FIELDS.split(",")) - {"asset_sub_type"}
    if "fields" in page:
        if (not isinstance(page["fields"], list)
                or not set(fields).union({"OBJECTID"}).issubset({f["name"] for f in page["fields"]})):
            return False
    if "geometryType" in page and page["geometryType"] != "esriGeometryPoint":
        return False
    if "spatialReference" in page and page["spatialReference"]["wkid"] != 4326:
        return False
    metadata = {k: v for k, v in page.items() if k not in (
        "features", "exceededTransferLimit", "fields", "geometryType", "spatialReference")}
    if not metadata:
        return "spatialReference" in page and "geometryType" in page
    expected = {"objectIdFieldName": "OBJECTID", "globalIdFieldName": "",
                "uniqueIdField": {"name": "OBJECTID", "isSystemMaintained": True}}
    return metadata == expected and metadata["uniqueIdField"]["isSystemMaintained"] is True


def facilities(categories):
    layer = get()
    stamp = layer["editingInfo"]["dataLastEditDate"]
    if layer["serviceItemId"] != ITEM or type(stamp) is not int or stamp <= 0:
        raise ValueError
    edited = datetime.fromtimestamp(stamp / 1000, timezone.utc)
    if edited > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError
    # Only names from KINDS enter the ArcGIS expression. Search text stays local.
    where = "data_status = 'Public' AND category IN ('" + "','".join(categories) + "')"
    index = get("/query", where=where, returnIdsOnly="true")
    if index.get("exceededTransferLimit", False) is not False:
        raise ValueError
    ids = index["objectIds"]
    if (not isinstance(ids, list) or any(type(i) is not int for i in ids)
            or len(ids) != len(set(ids))):
        raise ValueError
    rows, skipped = [], []
    remaining = set(ids)
    offset = 0
    for _ in range(10):
        page = get("/query", where=where, outFields=FIELDS, outSR=4326,
                   orderByFields="OBJECTID", resultOffset=offset, resultRecordCount=1000)
        if type(page.get("exceededTransferLimit", False)) is not bool:
            raise ValueError("Invalid transfer flag")
        if not ids:
            if (index.get("objectIdFieldName", "OBJECTID") != "OBJECTID" or not empty_page(page)
                    or ("objectIdFieldName" not in index and "spatialReference" not in page)
                    or set(index) - {"objectIdFieldName", "objectIds", "exceededTransferLimit"}):
                raise ValueError("Unverified empty facilities layer")
            break
        if (page["spatialReference"]["wkid"] != 4326 or page["geometryType"] != "esriGeometryPoint"
                or not isinstance(page["features"], list)
                or not page["features"]):
            raise ValueError
        offset += len(page["features"])
        for feature in page["features"]:
            attrs = feature.get("attributes") if isinstance(feature, dict) else None
            if not isinstance(attrs, dict):
                continue
            # A contradictory category or visibility means the server lost our filter.
            if (("data_status" in attrs and attrs["data_status"] != "Public")
                    or ("category" in attrs and attrs["category"] not in categories)):
                raise ValueError("Facility outside requested filter")
            if type(attrs.get("OBJECTID")) is not int:
                continue
            oid = attrs["OBJECTID"]
            if oid not in remaining:
                raise ValueError("Unexpected or duplicate facility ID")
            remaining.remove(oid)
            try:
                rows.append(record(feature, categories))
            except (KeyError, TypeError, ValueError):
                skipped.append(f'#{oid} {attrs.get("system_name") or "unnamed"}')
        if page.get("exceededTransferLimit", False) is False:
            break
    else:
        raise ValueError
    if offset != len(ids) or (ids and not rows):
        raise ValueError
    skipped.extend(f"#{oid} unreadable ID" for oid in sorted(remaining))
    return rows, edited, skipped


def source(edited=None):
    return provenance(LAYER, "Far North District Council", licence="CC BY 4.0",
                      latest_data=edited.isoformat() if edited else None)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="part of a name or location note, or a full ward name")
    parser.add_argument("--kind", choices=KINDS, help="one type of facility (jetty includes wharves)")
    add_spatial_arguments(parser)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        query = plain(args.query.strip()) if args.query is not None else ""
        if args.query is not None and not any(c.isalnum() for c in query):
            raise InputError("Supply part of a name or omit the search text.")
        rows, edited, skipped = facilities([KINDS[args.kind]] if args.kind else list(KINDS.values()))
        west, south, east, north = args.bbox or (-180, -90, 180, 90)
        area = [r for r in rows if west <= r["lon"] <= east and south <= r["lat"] <= north]
        hits = [r for r in area if query == plain(r["ward"])
                or any(query in plain(r[k]) for k in ("name", "location"))]
        warnings = ["Asset records do not confirm access, opening, water quality or safe launch conditions."]
        if skipped:
            skip_message = f"Skipped {len(skipped)} facilities: " + ", ".join(skipped)
            warnings.append(skip_message)
        elif not rows:
            warnings.append("No mapped facilities listed. Availability unknown.")
        elif not args.kind:
            missing = sorted(set(KINDS.values()) - {r["category"] for r in rows})
            if missing:
                warnings.append("No mapped facilities listed for " + ", ".join(missing) + ". Availability unknown.")
        if query:
            warnings.append("Text matches labels or a full ward name. Some points have no name or omit the town.")
        if datetime.now(timezone.utc) - edited > timedelta(days=90):
            warnings.append("The layer was last edited over 90 days ago. Locations may be stale.")
        meta = dict(source(edited), total=len(hits), listed=len(rows) + len(skipped), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    latest_data_scope="Layer data edit (UTC), individual record dates unknown",
                    coordinates="WGS84 longitude, latitude in degrees", warnings=warnings)
        if rows and not hits:
            if skipped:
                return error_envelope(6, "Cannot rule out matches. " + skip_message, meta)
            raise InputError("No matching mapped facility. Check kind, area and spelling. Missing labels can hide matches.")
        if args.format == "geojson":
            return geojson_envelope([{"type": "Feature", "properties": r,
                                      "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]}}
                                     for r in hits], meta)
        return result_envelope(hits, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), source())
    except nzfetch.Blocked as exc:
        return error_envelope(4, "Facilities map blocked or rate limited.", source(), retry_after=exc.retry_after)
    except (nzfetch.UnexpectedReply, KeyError, TypeError, ValueError, OverflowError, OSError):
        return error_envelope(6, "Facilities layer changed or incomplete. Check the council map.", source())
    except nzfetch.FetchError:
        return error_envelope(5, "Council map unavailable. Try later.", source())


def main(argv):
    data = lookup(argv)
    error = data.get("error")
    if "--json" in argv or any(arg == "--format" or arg.startswith("--format=") for arg in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        for r in data["results"]:
            subtype = r["asset_sub_type"]
            kind = f'{r["category"]} ({subtype})' if subtype and subtype != r["category"] else r["category"]
            print(kind, r["name"] or "(unnamed)", r["location"] or "", r["ward"] or "",
                  r["asset_status"] or "", r["lon"], r["lat"])
        m = data["meta"]
        print(m["total"], "matches of", m["listed"], "mapped entries, all pages read.", m["coordinates"])
        print(m["publisher"], m["licence"], LAYER, m["latest_data_scope"], m["latest_data"], "retrieved", m["retrieved_at"])
        print(*m["warnings"], sep="\n")
    return error["code"] if error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
