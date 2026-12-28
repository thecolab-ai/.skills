#!/usr/bin/env python3
"""Read Auckland Council track segment codes alongside the public map legend."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
import math
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

LAYER = "https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/TrackTrailCycleway/FeatureServer/0"
ITEM = "bfc82f2e2b7b448bb904096a5b51d491"
WEB_MAP = "https://www.arcgis.com/sharing/rest/content/items/4387e9e6a93f434ab4e9ac3845aabf4f/data"
OWNER = "Auckland Council"
FIELDS = "OBJECTID,TRACKNAME,CONDITIONSOFUSE,STATUS,WEBLINK,last_edited_date,KAURIDIEBACK_TRACK,KAURIDIEBACK_MITIGATED"
EXCLUDES = ("Closed", "Closed Dieback", "Proposed", "Permanent")
WARNING = ("Illustrative records only. Current access and safety unknown. A layer refresh is not "
           "a field inspection. Report every segment, including those omitted by the map filter. "
           "Auckland Council calls for independent verification on site.")
BATCH = 25


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def fetch_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **options)

    def target(value):
        parts = urlsplit(value)
        query = sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict"))
        port = 443 if parts.port is None else parts.port
        return parts.scheme, parts.hostname, port, unquote(parts.path).rstrip("/"), query

    if target(final) != target(url):
        raise ValueError("Redirect changed the ArcGIS layer or query")
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict) and any(k in data for k in ("next", "nextPage", "nextRecord", "resultPaginationToken")):
        raise ValueError("Unexpected ArcGIS continuation")
    return data


def request(path="", *, source=LAYER, **params):
    params.setdefault("f", "json")
    payload = fetch_json(source + path + "?" + urlencode(params),
                         timeout=20, max_bytes=4_000_000, allowed_hosts=("services1.arcgis.com", "www.arcgis.com"))
    if not isinstance(payload, dict):
        raise ValueError("unexpected ArcGIS response")
    if "error" in payload:
        code = payload["error"].get("code") if isinstance(payload["error"], dict) else None
        if code in (403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
        raise ValueError(f"ArcGIS rejected the query ({code})")
    return payload


def timestamp(ms):
    if type(ms) is not int:
        raise ValueError("missing or invalid ArcGIS date")
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)


def schema(layer, now):
    if (layer["serviceItemId"] != ITEM or layer["geometryType"] != "esriGeometryPolyline"
            or layer["objectIdField"] != "OBJECTID" or layer["name"] != "TrackTrailCycleway"):
        raise ValueError("unexpected Auckland layer")
    edited = timestamp(layer["editingInfo"]["dataLastEditDate"])
    if edited > now:
        raise ValueError(f"future layer edit {edited.isoformat()}")
    status, = [f["domain"] for f in layer["fields"] if f["name"] == "STATUS"]
    labels = {}
    for pair in status["codedValues"]:
        code, name = pair["code"], pair["name"]
        if (not isinstance(code, str) or not code or code in labels
                or not isinstance(name, str) or not name.strip()):
            raise ValueError("invalid track status domain")
        labels[code] = name
    if not labels or status["type"] != "codedValue":
        raise ValueError("missing status labels")
    return edited.isoformat().replace("+00:00", "Z"), labels, now - edited > timedelta(days=14)


def map_legend(data):
    tracks, = [x for x in data["operationalLayers"] if x.get("itemId") == ITEM]
    definition = tracks["layerDefinition"]
    renderer = definition["drawingInfo"]["renderer"]
    expected = "STATUS NOT IN " + str(EXCLUDES)
    if (tracks["url"] != LAYER or definition["definitionExpression"] != expected
            or renderer["field1"] != "STATUS" or renderer["type"] != "uniqueValue"):
        raise ValueError("public track map filter or symbols changed")
    labels = {}
    for entry in renderer["uniqueValueInfos"]:
        value, label = entry["value"], entry["label"]
        if (not isinstance(value, str) or value in labels or value in EXCLUDES
                or not isinstance(label, str) or not label.strip()):
            raise ValueError("invalid legend")
        labels[value] = label
    if not labels:
        raise ValueError("empty legend")
    return labels


def plain(text, *, keep_dashes=False):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", "-" if keep_dashes else " ", text).casefold().split())


def name_clause(field, text):
    # ArcGIS SQL LIKE supports character sets. Search both source spellings
    # (e.g. Awhitu and Āwhitu) before imposing the segment limit.
    letters = dict(zip("AEIOU ", ("[AĀ]", "[EĒ]", "[IĪ]", "[OŌ]", "[UŪ]", "[ ‐‑‒–—―−-]")))
    literal = text
    text = " ".join(text.replace("-", " ").split())
    variants = [text]
    if " -" in literal or "- " in literal:
        variants.append(literal.replace("-", " "))
    # The layer uses possessives and prefixes such as O'Brien and D'Oyly.
    for match in re.finditer(r"\b[OD](?=[A-Z ])|(?<=[A-Z])(?=S\b)", text):
        variants.append(text[:match.end()] + "[''’]" + text[match.end():])
    patterns = ["".join(letters.get(c, c) for c in v) for v in variants]
    if field == "TRACKNAME":
        # Some published names have an extra space (Cowes Bay  Road).
        # Keep these alternatives literal to limit the encoded query size.
        patterns.extend(text[:i] + " " + text[i:] for i, c in enumerate(text) if c == " ")
    return "(" + " OR ".join(f"UPPER({field}) LIKE '%{v}%'" for v in patterns) + ")"


def selection(args):
    clauses = []
    for value, field in ((args.name, "TRACKNAME"), (args.park, "CONDITIONSOFUSE")):
        if value is None:
            continue
        text = plain(value, keep_dashes=True)
        if (len(text) > 90 or sum(c.isalnum() for c in text) < 3
                or any(not c.isalnum() and c not in " -./&()" for c in text)):
            raise InvalidInput("use at least three letters or digits without wildcards")
        clauses.append(name_clause(field, text.upper()))
    if not clauses and not args.bbox:
        raise InvalidInput("supply --name, --park or a WGS84 bounding box")
    query = {"where": " AND ".join(clauses) or "1=1"}
    if args.bbox:
        query.update(inSR=4326, geometry=",".join(map(str, args.bbox)),
                     geometryType="esriGeometryEnvelope", spatialRel="esriSpatialRelIntersects")
    return query


def record(attrs, labels, legend, now):
    code = attrs["STATUS"]
    if code is not None and code not in labels:
        raise ValueError("unrecognised access code")
    row = dict(object_id=attrs["OBJECTID"], status_code=code, access=labels.get(code),
               excluded_by_map_filter=code is None or code in EXCLUDES, legend=legend.get(code))
    for key, field in (("track", "TRACKNAME"), ("park", "CONDITIONSOFUSE"), ("park_url", "WEBLINK")):
        value = attrs[field]
        if value is not None and (not isinstance(value, str) or "\ufffd" in value):
            raise ValueError(f"invalid {field}")
        text = (value or "").strip()
        row[key] = None if text.casefold() == "<null>" else text or None
    for field in ("KAURIDIEBACK_TRACK", "KAURIDIEBACK_MITIGATED"):
        value = attrs.get(field)
        if value is not None and (type(value) is not int or value not in (0, 1)):
            raise ValueError(f"invalid {field}")
        row[field.lower()] = value
    modified = attrs["last_edited_date"]
    if modified is not None:
        modified = timestamp(modified)
        if modified > now:
            raise ValueError("future segment edit")
    row["modified"] = modified.isoformat().replace("+00:00", "Z") if modified else None
    return row


def geometry(item):
    coords, kind = item["coordinates"], item["type"]
    if kind not in ("LineString", "MultiLineString") or not isinstance(coords, list) or not coords:
        raise ValueError("expected track lines")
    for line in [coords] if kind == "LineString" else coords:
        if not isinstance(line, list) or len(line) < 2:
            raise ValueError("incomplete track line")
        for lon, lat in line:
            if (not all(type(n) in (float, int) and math.isfinite(n) for n in (lon, lat))
                    or not -180 <= lon <= 180 or not -90 <= lat <= 90):
                raise ValueError("invalid WGS84 coordinate")
    return item


def lookup(args):
    query = selection(args)
    layer = request()
    now = datetime.now(timezone.utc)
    edited, labels, stale = schema(layer, now)
    legend = map_legend(request(source=WEB_MAP))
    response = request("/query", returnIdsOnly="true", **query)
    ids = response["objectIds"]
    if (response.get("exceededTransferLimit", False) is not False or response["objectIdFieldName"] != "OBJECTID"
            or not isinstance(ids, list) or any(type(i) is not int or i <= 0 for i in ids)
            or len(set(ids)) != len(ids)
            or ("count" in response and (type(response["count"]) is not int or response["count"] != len(ids)))):
        raise ValueError("incomplete or invalid ID list")
    if not ids and set(response) != {"objectIdFieldName", "objectIds"}:
        raise ValueError("Unrecognised empty segment index")
    if len(ids) > 100:
        raise InvalidInput(f"{len(ids)} matched. Narrow to 100 segments or fewer with --name, --park or --bbox")
    geo = args.format == "geojson"
    ids.sort()
    rows, skipped = {}, {}
    for offset in range(0, len(ids), BATCH):
        batch = ids[offset:offset+BATCH]
        page = request("/query", objectIds=",".join(map(str, batch)), outFields=FIELDS,
                       outSR=4326, returnGeometry="true" if geo else "false", f="geojson" if geo else "json")
        if (not isinstance(page["features"], list) or page.get("exceededTransferLimit", False) is not False
                or len(page["features"]) != len(batch)
                or (geo and (page["type"] != "FeatureCollection"
                             or page["crs"]["properties"]["name"] != "EPSG:4326"))):
            raise ValueError("incomplete batch or unexpected coordinate system")
        remaining = set(batch)
        for feature in page["features"]:
            attrs = feature.get("properties" if geo else "attributes") if isinstance(feature, dict) else None
            oid = attrs.get("OBJECTID") if isinstance(attrs, dict) else None
            if type(oid) is not int or oid <= 0:
                continue  # Unidentified rows are accounted for against the index below.
            if oid not in remaining:
                raise ValueError("unexpected segment ID")
            remaining.remove(oid)
            try:
                row = record(attrs, labels, legend, now)
                if geo:
                    line = geometry(feature["geometry"])
            except (TypeError, KeyError, ValueError, OverflowError) as exc:
                skipped[f"OBJECTID {oid}"] = str(exc)
                continue
            # ArcGIS searches the literal "<Null>" before we display it as unknown.
            if ((args.name and plain(args.name) not in plain(attrs["TRACKNAME"]))
                    or (args.park and plain(args.park) not in plain(attrs["CONDITIONSOFUSE"]))):
                raise ValueError("segment outside requested name or park")
            rows[oid] = dict(type="Feature", properties=row, geometry=line) if geo else row
        for oid in sorted(remaining):
            skipped[f"OBJECTID {oid}"] = "missing or invalid segment ID"
    if skipped and not rows:
        raise ValueError(f"No verifiable segments. Skipped {len(skipped)}: {', '.join(skipped)}")
    meta = provenance(LAYER, OWNER, licence="© Auckland Council. No open licence identified.", latest_data=edited)
    meta.update(total=len(ids), returned=len(rows), paging_complete=True, warning=WARNING + (" Stale layer, over 14 days old." if stale else ""),
                skipped=list(skipped), skipped_count=len(skipped), skip_reasons=skipped, partial=bool(skipped),
                map_source=WEB_MAP)
    if not ids:
        meta["warning"] += " None listed. Coverage and access unknown."
    records = [rows[k] for k in sorted(rows)]
    return geojson_envelope(records, meta) if geo else result_envelope(records, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="substring of a track name, macrons optional")
    parser.add_argument("--park", help="substring of the park label")
    parser.add_argument("--json", action="store_true", help="print records and provenance as JSON")
    add_spatial_arguments(parser)
    machine = "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv)
    retry = None
    try:
        data = lookup(parser.parse_args(argv))
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: blocked: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.UnexpectedReply:
        code, message = 6, "invalid ArcGIS JSON"
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        code, message = 6, f"track map data error: {exc}"
    else:
        if machine:
            print(json.dumps(data, ensure_ascii=False))
        else:
            meta = data["meta"]
            print(f"{OWNER} | {LAYER} | {meta['returned']} of {meta['total']} segments")
            print(f"Layer edit {meta['latest_data']} | retrieved {meta['retrieved_at']} | {meta['licence']}")
            print("Map legend and filter", WEB_MAP)
            print(meta["warning"])
            if meta["skipped_count"]:
                print(f"Partial results, skipped {meta['skipped_count']} segments")
                for label, reason in meta["skip_reasons"].items():
                    print(f"  {label} | {reason}")
            for row in data["results"]:
                print(" | ".join(f"{key}={value if value is not None else 'unknown'}" for key, value in row.items()))
        return 0
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(LAYER, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
