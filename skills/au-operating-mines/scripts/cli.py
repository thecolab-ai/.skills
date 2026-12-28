#!/usr/bin/env python3
"""Find Australian mine points on Geoscience Australia's published map."""
import html
import unicodedata
import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import sys

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

ROOT = "https://services.ga.gov.au/gis/rest/services/AustralianOperatingMines/MapServer"
OWNER = "Geoscience Australia"
LICENCE = "© Commonwealth of Australia (Geoscience Australia). CC BY 4.0, https://creativecommons.org/licenses/by/4.0/"
LAYERS = {"operating": (0, "Operating mine"), "developing": (1, "Developing mine"),
          "care": (2, "Care and maintenance")}
STATES = ("ACT", "IOT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA")
WARNING = ("Published map edition only. Status may have changed. Points do not show boundaries. "
           "Commodity groups do not confirm production of each listed mineral.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def fetch(url):
    data = nzfetch.fetch_json(url, timeout=15, max_bytes=4_000_000, allowed_hosts={"services.ga.gov.au"}, same_page=True)
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict) and error.get("code") in (401, 403, 429, 498, 499):
        raise nzfetch.Blocked(f"ArcGIS refused request (code {error['code']})")
    empty_page.no_error(data)
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit"):
        raise ValueError("Unexpected or truncated ArcGIS response")
    return data


def clean(value):
    return value.strip() if isinstance(value, str) and "\ufffd" not in value else ""


def point(feature, attrs, expected):
    name, state = clean(attrs.get("name")), clean(attrs.get("state"))
    group = clean(attrs.get("commodity_group"))
    if not name or state not in STATES or not group or clean(attrs.get("status")) != expected:
        raise ValueError("Incomplete attributes or unexpected layer status")
    geom = feature.get("geometry")
    if not isinstance(geom, dict):
        raise ValueError("Missing mine point")
    x, y = geom.get("x"), geom.get("y")
    if not all(type(v) in (float, int) and math.isfinite(v) for v in (x, y)) or not (90 <= x <= 170 and -56 <= y < 0):
        raise ValueError("Invalid Australian mine coordinates")
    return dict(objectid=attrs["objectid"], name=name, state=state, commodity_group=group,
                status=expected, longitude=x, latitude=y)


def read_layer(layer):
    index, expected = LAYERS[layer]
    query = f"{ROOT}/{index}/query?where=1%3D1&"
    ids = fetch(query + "returnIdsOnly=true&f=json")
    # The service answers an empty layer with a null ID list.
    keys = [] if ids.get("objectIds", "") is None else ids.get("objectIds")
    if (ids.get("objectIdFieldName") != "objectid" or not isinstance(keys, list)
            or not all(type(k) is int for k in keys) or len(keys) != len(set(keys))):
        raise ValueError(f"Missing or duplicate IDs in {layer}")
    data = fetch(query + "outFields=*&outSR=4326&orderByFields=objectid&f=json")
    ref = data.get("spatialReference")
    features = data.get("features")
    if (data.get("geometryType") != "esriGeometryPoint" or not isinstance(ref, dict)
            or ref.get("wkid") != 4326 or not isinstance(features, list)):
        raise ValueError("Expected WGS84 mine point features")
    seen, records, skipped, sources = set(), [], [], set()
    for feature in features:
        attrs = feature.get("attributes") if isinstance(feature, dict) else None
        if not isinstance(attrs, dict) or type(attrs.get("objectid")) is not int or attrs["objectid"] in seen:
            raise ValueError("Unverifiable or repeated mine ID")
        seen.add(attrs["objectid"])
        try:
            source = clean(attrs.get("source"))
            if not re.fullmatch(r"Australian Operating Mines Map 20[0-9]{2}, https://doi.org/10\.26186/[0-9]+", source):
                raise ValueError("Unknown map citation")
            sources.add(source)
            records.append(point(feature, attrs, expected))
        except ValueError as exc:
            skipped.append(dict(layer=layer, objectid=attrs["objectid"], name=clean(attrs.get("name")), reason=str(exc)))
    if seen != set(keys) or (keys and (not records or len(sources) != 1)):
        raise ValueError(f"Incomplete, changed or mixed {layer} layer")
    return records, skipped, sources


def matches(record, args):
    if args.state and record["state"] != args.state:
        return False
    if args.name and plain(args.name) not in plain(record["name"]):
        return False
    if args.bbox:
        west, south, east, north = args.bbox
        return west <= record["longitude"] <= east and south <= record["latitude"] <= north
    return True


def current_year():
    return datetime.now(timezone.utc).year


def lookup(args):
    layers = [args.status] if args.status else list(LAYERS)
    records, skipped, citations = [], [], set()
    for layer in layers:
        rows, errors, source = read_layer(layer)
        records.extend(rows)
        skipped.extend(errors)
        citations |= source
    if len(citations) > 1:
        raise ValueError("Inconsistent map editions")
    citation = citations.pop() if citations else None
    year = citation.split(",")[0].split()[-1] if citation else None
    age = current_year() - int(year) if year else 0
    if age < 0:
        raise ValueError(f"Future map edition {year}")
    selected = [r for r in records if matches(r, args)]
    if not selected and skipped:
        raise ValueError(f"No match, but {len(skipped)} mapped sites could not be read")
    if not selected and records:
        raise Invalid(f"No matching mine points in the {year} map")
    meta = provenance(ROOT, OWNER, licence=LICENCE, latest_data=year)
    meta.update(total=len(records)+len(skipped), returned=len(selected), skipped_count=len(skipped),
                skipped=skipped, partial=bool(skipped), paging_complete=True, layers=layers,
                citation=citation, crs="WGS84", warning=WARNING)
    if not records:
        meta["warning"] += " No mine points listed in the selected map layers. Mines on the ground are unknown."
    if age > 2:
        meta["warning"] += " Map edition over two years old."
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="Mine name contains this text")
    parser.add_argument("--status", choices=LAYERS)
    parser.add_argument("--state", type=str.upper, choices=STATES)
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)

    def fail(code, message, retry=None):
        if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
            print(json.dumps(error_envelope(code, message, provenance(ROOT, OWNER, licence=LICENCE), retry_after=retry)))
        else:
            print(f"au-operating-mines: {message} ({ROOT})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        if args.name is not None and not plain(args.name):
            raise Invalid("Supply part of a mine name")
        data = lookup(args)
    except Invalid as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return fail(6, f"Cannot verify mine map: {exc}")
    meta = data["meta"]
    if args.format == "geojson":
        features = []
        for record in data["results"]:
            coords = [record["longitude"], record["latitude"]]
            features.append(dict(type="Feature", geometry=dict(type="Point", coordinates=coords), properties=record))
        print(json.dumps(geojson_envelope(features, meta)))
    elif args.json or "--format" in argv or "--format=json" in argv:
        print(json.dumps(data))
    else:
        print(meta["citation"] or "Map edition unknown", "|", meta["returned"], "of", meta["total"], "mapped sites")
        print(meta["warning"])
        if meta["partial"]:
            print("Partial, skipped", meta["skipped_count"], meta["skipped"])
        print("ID | Name | State | Status | Commodity group | WGS84 longitude, latitude")
        for r in data["results"]:
            print("{objectid} | {name} | {state} | {status} | {commodity_group} | {longitude}, {latitude}".format(**r))
        print(LICENCE)
        print("Retrieved", meta["retrieved_at"], ROOT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
