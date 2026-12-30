#!/usr/bin/env python3
"""Find Northland Regional Council mooring map records by number or bounding box."""
import argparse
import html
import unicodedata
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import math
import re
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

LAYER = "https://services2.arcgis.com/J8errK5dyxu7Xjf7/ArcGIS/rest/services/IRIS_Moorings__Public/FeatureServer/0"
ITEM = "186d23ac3fa0453a9722411bb0fbe4bc"
FIELDS = "OBJECTID,IRISID,MooringNumber,ActivitySubType,MaxVesselLengthPermitted"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **options)
    # A canonical redirect may reorder or re-encode parameters. Keep duplicates and blanks.
    expected, actual = urlsplit(url), urlsplit(final)
    params = sorted(parse_qsl(expected.query, keep_blank_values=True))
    if (actual.fragment or actual.scheme != expected.scheme or actual.netloc.lower() != expected.netloc.lower()
            or actual.path.removesuffix("/") != expected.path
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) != params):
        raise ValueError("Redirect changed the source or query")
    return json.loads(body.decode("utf-8"))


def get(path="", **params):
    url = LAYER + path + "?" + urlencode({"f": "json", **params})
    data = fetch_json(url, timeout=15, allowed_hosts={"services2.arcgis.com"}, max_bytes=2_000_000)
    if not isinstance(data, dict):
        raise ValueError
    if "error" in data:
        code = data["error"]["code"]
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked("Access refused")
        if isinstance(code, int) and code >= 500:
            raise nzfetch.FetchError("Service unavailable")
        raise ValueError
    return data


def plain(text):
    """Keep punctuation outside the prefix while normalising dash styles."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[\u2010-\u2015\u2212]", "-", text).casefold().split())


def identifier(value):
    # Printed prefixes may be separated from their digits in a transcription.
    return re.sub(r"^([a-z]+)[ -]+(?=[0-9])", r"\1", plain(value)).upper()


def number_filter(number):
    if not number:
        return "1=1"
    # Keep both spellings in the server search. Local matching still checks
    # the complete number, so e.g. M152 cannot return M1521.
    compact = f"UPPER(MooringNumber) LIKE '%{number}%'"
    separated = re.sub(r"^([A-Z]+)(?=[0-9])", r"\1[ -]", number)
    if separated == number:
        return compact
    return f"({compact} OR UPPER(MooringNumber) LIKE '%{separated}%')"


def record(feature):
    data, point = feature["attributes"], feature["geometry"]
    x, y = point["x"], point["y"]
    if (type(x) not in (int, float) or type(y) not in (int, float)
            or not (172 < x < 176 and -37 < y < -34) or type(data["OBJECTID"]) is not int):
        raise ValueError
    maximum = data["MaxVesselLengthPermitted"]
    if maximum is not None and (type(maximum) not in (float, int) or not math.isfinite(maximum) or maximum < 0):
        raise ValueError
    labels = []
    for key in ("MooringNumber", "ActivitySubType", "IRISID"):
        value = data.get(key) if key == "IRISID" else data[key]
        if value is not None and (not isinstance(value, str) or "�" in value):
            raise ValueError
        labels.append(value.strip() or None if value else None)
    row = dict(id=data["OBJECTID"], number=labels[0], reference=labels[2], mooring_type=labels[1],
               max_vessel_length_permitted=maximum, lon=x, lat=y)
    if "IRISID" not in data:
        row["warning"] = "Source omitted IRISID. Reference unknown."
    return row


def moorings(number, bbox):
    layer = get()
    stamp = layer["editingInfo"]["dataLastEditDate"]
    if (layer["serviceItemId"] != ITEM or layer["name"] != "Moorings" or type(stamp) is not int or stamp <= 0
            or layer["objectIdField"] != "OBJECTID" or layer["geometryType"] != "esriGeometryPoint"
            or not set(FIELDS.split(",")).issubset({field["name"] for field in layer["fields"]})):
        raise ValueError
    edited = datetime.fromtimestamp(stamp / 1000, timezone.utc)
    if edited > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError
    # Some identifiers have trailing spaces. Fetch candidates and compare stripped labels locally.
    params = {"where": number_filter(number)}
    if bbox:
        w, s, e, n = bbox
        if w > 176 or e < 172 or n < -37 or s > -34:
            raise InputError("Box outside Northland map area.")
        # Pad candidate envelope for coordinate transformation, then use the exact requested box.
        envelope = (max(172, w - .0001), max(-37, s - .0001), min(176, e + .0001), min(-34, n + .0001))
        params.update(geometry=",".join(map(str, envelope)), geometryType="esriGeometryEnvelope",
                      inSR=4326, spatialRel="esriSpatialRelIntersects")
    index = get("/query", **params, returnIdsOnly="true")
    ids = index["objectIds"]
    if not ids and index.keys() - {"objectIdFieldName", "objectIds", "count", "exceededTransferLimit"}:
        raise ValueError("Unrecognised empty ID response")
    if ids is None:
        reply = get("/query", **params, returnCountOnly="true")
        if (type(reply.get("count")) is not int or reply["count"] != 0
                or reply.get("exceededTransferLimit", False) is not False
                or reply.keys() - {"count", "exceededTransferLimit"}):
            raise ValueError("Unconfirmed empty mooring count")
        ids = []
    if (not isinstance(ids, list) or any(type(i) is not int for i in ids) or len(ids) != len(set(ids))
            or index.get("exceededTransferLimit", False) is not False or index["objectIdFieldName"] != "OBJECTID"):
        raise ValueError
    if "count" in index and (type(index["count"]) is not int or index["count"] != len(ids)):
        raise ValueError("Inconsistent mooring count")
    if not ids:
        return [], edited, []
    if len(ids) > 500:
        raise InputError("Over 500 candidate records. Narrow the box or give the full mooring number.")
    features = []
    for _ in range(10):
        page = get("/query", **params, outFields=FIELDS, outSR=4326,
                   orderByFields="OBJECTID", resultOffset=len(features), resultRecordCount=100)
        if (page["spatialReference"]["wkid"] != 4326 or page["geometryType"] != "esriGeometryPoint"
                or not isinstance(page["features"], list) or not page["features"]):
            raise ValueError
        features.extend(page["features"])
        if page.get("exceededTransferLimit", False) is False:
            break
    else:
        raise ValueError
    if len(features) != len(ids):
        raise ValueError
    remaining = set(ids)
    rows = []
    for feature in features:
        try:
            oid = feature["attributes"]["OBJECTID"]
        except (KeyError, TypeError):
            continue
        if type(oid) is not int:
            continue
        if oid not in remaining:
            raise ValueError
        remaining.remove(oid)
        try:
            rows.append(record(feature))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    skipped = sorted(set(ids) - {row["id"] for row in rows})
    return rows, edited, skipped


def source(edited=None):
    return provenance(LAYER, "Northland Regional Council",
                      licence="NRC item labels CC BY 4.0 and specifies non-commercial use. Attribute NRC.",
                      latest_data=edited.isoformat() if edited else None)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("number", nargs="?", help="full mooring number such as M1521")
    add_spatial_arguments(parser)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        number = args.number
        if number is not None:
            number = identifier(number)
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9 ./-]{0,49}", number):
                raise InputError("Use the printed mooring number with letters, digits, spaces, dots, / or -.")
        elif not args.bbox:
            raise InputError("Supply a mooring number or --bbox west,south,east,north.")
        rows, edited, skipped = moorings(number, args.bbox)
        w, s, e, n = args.bbox or (-180, -90, 180, 90)
        hits = [r for r in rows if w <= r["lon"] <= e and s <= r["lat"] <= n and
                (number is None or identifier(r["number"]) == number)]
        if skipped and not hits:
            return error_envelope(6, f"Cannot verify matches. Skipped {len(skipped)} mooring IDs {skipped}.", source(edited))
        if rows and not hits:
            raise InputError("No exact mapped match. Check the number and box. Coverage unknown.")
        warnings = ["Map records only. No navigation, availability, occupancy or permission information.",
                    "Maximum vessel length units are unspecified. Null fields and zero limits have unknown meaning."]
        if skipped:
            warnings.append(f"Partial result. Skipped {len(skipped)} malformed mooring IDs {skipped}.")
        warnings.extend(sorted({r["warning"] for r in hits if "warning" in r}))
        if not rows:
            warnings.append("None listed. Map coverage and availability unknown.")
        if datetime.now(timezone.utc) - edited > timedelta(days=90):
            warnings.append("Layer last edited over 90 days ago. Records may be stale.")
        meta = dict(source(edited), total=len(hits), candidates=len(rows) + len(skipped), paging_complete=True,
                    skipped_count=len(skipped), skipped_ids=skipped,
                    latest_data_scope="Layer data edit in UTC. Individual record dates unknown.",
                    coordinates="WGS84 longitude, latitude in degrees", length_unit=None, warnings=warnings,
                    terms_url="https://www.arcgis.com/home/item.html?id=" + ITEM)
        if args.format == "geojson":
            return geojson_envelope([{"type": "Feature", "properties": r,
                                      "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]}}
                                     for r in hits], meta)
        return result_envelope(hits, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), source())
    except nzfetch.Blocked as exc:
        return error_envelope(4, "Moorings map blocked or rate limited.", source(), retry_after=exc.retry_after)
    except (nzfetch.UnexpectedReply, KeyError, TypeError, ValueError, OverflowError, OSError):
        return error_envelope(6, "Mooring data changed or incomplete. Check the council map.", source())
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
            print(r["number"] or "(unnumbered)", r["mooring_type"] or "(unknown type)", "IRIS", r["reference"] or "unknown",
                  r["lon"], r["lat"], "max vessel length (unit unknown)", r["max_vessel_length_permitted"])
        m = data["meta"]
        print(m["total"], "matches of", m["candidates"], "candidates, all pages read.", m["coordinates"])
        print(m["publisher"], m["licence"], m["terms_url"])
        print(LAYER, m["latest_data_scope"], m["latest_data"], "retrieved", m["retrieved_at"])
        print(*m["warnings"], sep="\n")
    return error["code"] if error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
