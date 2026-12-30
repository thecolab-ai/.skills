#!/usr/bin/env python3
"""Read National Tracks pilot segment labels from Herenga ā Nuku."""
import argparse
import html
import re
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

LAYER = "https://services2.arcgis.com/b5ADKIcWivL5vNaV/arcgis/rest/services/National_Tracks_Dataset_Pilot/FeatureServer/0"
ITEM = "c67fa9a4ccae429faae8461bb5f5866e"
OWNER = "Herenga ā Nuku Aotearoa, Outdoor Access Commission"
CODES = ("Walk", "Bike", "Horse", "MobilityAccess", "OffRoadVehicle", "DogAccess", "Status")
TEXT = ("Name", "MainTrail", "Locality", "DataSupplier", "LocalAuthority", "ConditionsOfUse", "WebLink", "DogWebLink",
        "ManagedBy", "Description")
FIELDS = ",".join(("OBJECTID", "DateModified", *TEXT, *CODES))
WARNING = ("Monthly pilot. Coverage is incomplete and data may be out of date. Status and access labels "
           "describe mapped segments only. Current access, conditions, permission and safety are unknown.")
BATCH = 25


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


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


def request(path="", **params):
    params.setdefault("f", "json")
    payload = fetch_json(LAYER + path + "?" + urlencode(params),
                         timeout=20, max_bytes=4_000_000, allowed_hosts=("services2.arcgis.com",))
    if not isinstance(payload, dict):
        raise ValueError("unexpected ArcGIS response")
    if "error" in payload:
        code = payload["error"].get("code") if isinstance(payload["error"], dict) else None
        if code in (401, 403, 429, 498, 499):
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
            or layer["objectIdField"] != "OBJECTID" or layer["name"] != "Tracks"):
        raise ValueError("unexpected pilot layer")
    edited = timestamp(layer["editingInfo"]["dataLastEditDate"])
    if edited > now:
        raise ValueError(f"future layer edit {edited.isoformat()}")
    domains = {}
    for field in layer["fields"]:
        name = field["name"]
        if name not in CODES:
            continue
        if name in domains or field["domain"]["type"] != "codedValue":
            raise ValueError("changed track domains")
        labels = {}
        for pair in field["domain"]["codedValues"]:
            code, label = pair["code"], pair["name"]
            if (type(code) not in (str, int) or code in labels or not isinstance(label, str)
                    or not label.strip() or "\ufffd" in label):
                raise ValueError("invalid track code")
            labels[code] = label
        if not labels:
            raise ValueError("empty track domain")
        domains[name] = labels
    if set(domains) != set(CODES):
        raise ValueError("missing access labels")
    return edited.isoformat().replace("+00:00", "Z"), domains


def plain(text):
    """Fold macrons while preserving other letters such as the ö in Ragnarök."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFC", text)
    text = text.translate(str.maketrans("āēīōūĀĒĪŌŪ", "aeiouAEIOU"))
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def name_filter(text):
    # ArcGIS supports LIKE character classes, but treats macrons as distinct.
    # Only widen the gaps between letters on names containing quotes, so a
    # search like Bells also finds Bell's without matching every B...E...L...
    vowels = dict(zip("AEIOU", ("[AĀ]", "[EĒ]", "[IĪ]", "[OŌ]", "[UŪ]")))
    parts = [vowels.get(c, "[[]" if c == "[" else c) for c in text.upper()]
    pattern = "".join(parts).replace(" ", "%")
    quoted = "%".join(c for c in parts if c != " ")
    return "(" + " OR ".join(
        f"UPPER({field}) LIKE '%{pattern}%' OR "
        f"({field} LIKE '%[''’‘ʼ“”\"]%' AND UPPER({field}) LIKE '%{quoted}%')"
        for field in ("Name", "MainTrail")) + ")"


def selection(args):
    if args.name is None and not args.bbox:
        raise InvalidInput("supply a track name or WGS84 bounding box")
    query = {"where": "1=1"}
    if args.name is not None:
        text = plain(args.name)
        if (len(text) > 90 or sum(c.isalnum() for c in text) < 3
                or any(not c.isalnum() and c not in " ./&(),:!#@[]" for c in text)
                or "\n" in args.name or "\r" in args.name):
            raise InvalidInput("use at least three letters or digits from a track name without wildcards")
        query["where"] = name_filter(text)
    if args.bbox:
        query.update(inSR=4326, geometry=",".join(map(str, args.bbox)),
                     geometryType="esriGeometryEnvelope", spatialRel="esriSpatialRelIntersects")
    return query


def record(attrs, domains, now, unmapped):
    row = {"object_id": attrs["OBJECTID"]}
    for key in TEXT:
        value = attrs.get(key) if key in ("ManagedBy", "Description") else attrs[key]
        if value is not None and (not isinstance(value, str) or "\ufffd" in value):
            raise ValueError(f"unexpected {key}")
        row[key] = (value or "").strip() or None
    if not row["DataSupplier"]:
        raise ValueError("missing track supplier")
    modified = attrs["DateModified"]
    if modified is not None:
        modified = timestamp(modified)
        if modified > now:
            raise ValueError("future segment edit")
    row["modified"] = modified.isoformat().replace("+00:00", "Z") if modified else None
    for key in CODES:
        code = attrs[key]
        if code is None:
            row[key] = None
        elif type(code) is str:
            if "\ufffd" in code:
                raise ValueError(f"unexpected {key}")
            stripped = code.strip()
            if not stripped:
                row[key] = None
            elif code in domains[key]:
                row[key] = domains[key][code]
            elif stripped in domains[key]:
                row[key] = domains[key][stripped]
            else:
                row[key] = stripped
                unmapped.add(f"{key}={stripped}")
        elif type(code) is int:
            if code in domains[key]:
                row[key] = domains[key][code]
            else:
                row[key] = str(code)
                unmapped.add(f"{key}={code}")
        else:
            raise ValueError(f"invalid {key} type")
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


def attributes(page, ids, geo, skipped):
    if (page.get("exceededTransferLimit", False) is not False or not isinstance(page["features"], list)
            or len(page["features"]) != len(ids)
            or (geo and page.get("properties", {}).get("exceededTransferLimit"))
            or (geo and (page["type"] != "FeatureCollection"
                         or page["crs"]["properties"]["name"] != "EPSG:4326"))):
        raise ValueError("incomplete batch or unexpected coordinate system")
    remaining = set(ids)
    for feature in page["features"]:
        try:
            attrs = feature["properties" if geo else "attributes"]
            oid = attrs["OBJECTID"]
        except (TypeError, KeyError):
            continue
        if type(oid) is not int:
            continue
        if oid not in remaining:
            raise ValueError("unexpected segment ID")
        remaining.remove(oid)
        yield oid, attrs, feature
    skipped.extend(sorted(remaining))


def matches(attrs, name):
    return any(name in plain(attrs[k]) for k in ("Name", "MainTrail"))


def segment_ids(query):
    response = request("/query", returnIdsOnly="true", **query)
    ids = response["objectIds"]
    if not ids and response.keys() - {"objectIdFieldName", "objectIds", "count", "exceededTransferLimit"}:
        raise ValueError("Unrecognised empty ID response")
    if "count" in response and (type(response["count"]) is not int or response["count"] != len(ids)):
        raise ValueError("Inconsistent map count")
    if (response.get("exceededTransferLimit", False) is not False or response["objectIdFieldName"] != "OBJECTID"
            or not isinstance(ids, list) or any(type(i) is not int or i <= 0 for i in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("incomplete or invalid ID list")
    return ids


def lookup(args):
    query = selection(args)
    layer = request()
    now = datetime.now(timezone.utc)
    edited, domains = schema(layer, now)
    ids = segment_ids(query)
    candidates = len(ids)
    skipped = []
    name = plain(args.name)
    literal = None
    # A short name can match hundreds of loose LIKE candidates. Read just
    # their names in one bounded page before applying the 100-segment cap.
    if name and 100 < candidates <= 2000:
        page = request("/query", **query, outFields="OBJECTID,Name,MainTrail", returnGeometry="false")
        matched = []
        for oid, attrs, _ in attributes(page, ids, False, skipped):
            if any(k not in attrs or (attrs[k] is not None and
                   (not isinstance(attrs[k], str) or "\ufffd" in attrs[k]))
                   for k in ("Name", "MainTrail")):
                skipped.append(oid)
            elif matches(attrs, name):
                matched.append(oid)
        ids = matched
    if name and len(ids) > 100:
        # A macron or punctuation can distinguish a small literal search
        # from hundreds of folded matches. Retain the original CLI lookup.
        original = unicodedata.normalize("NFC", args.name.strip())
        if len(original) <= 90 and all(c.isalnum() or c in " \u00a0-–'’./&(),:!\"#@[]" for c in original):
            literal = original.upper()
            escaped = literal.replace("'", "''").replace("[", "[[]")
            where = f"(UPPER(Name) LIKE '%{escaped}%' OR UPPER(MainTrail) LIKE '%{escaped}%')"
            exact = segment_ids(dict(query, where=where))
            if 0 < len(exact) <= 100:
                ids = exact
                skipped = []
    if len(ids) > 100:
        raise InvalidInput(f"{len(ids)} candidate segments. Narrow to 100 segments or fewer with --name or --bbox")
    geo = args.format == "geojson"
    ids.sort()
    rows = {}
    unmapped = set()
    missing = set()
    for offset in range(0, len(ids), BATCH):
        batch = ids[offset:offset+BATCH]
        page = request("/query", objectIds=",".join(map(str, batch)), outFields=FIELDS,
                       outSR=4326, returnGeometry="true" if geo else "false", f="geojson" if geo else "json")
        for oid, attrs, feature in attributes(page, batch, geo, skipped):
            codes = set()
            try:
                row = record(attrs, domains, now, codes)
                if literal and not any(literal in (row[k] or "").upper() for k in ("Name", "MainTrail")):
                    raise ValueError("different literal spelling")
                if name and not matches(row, name):
                    continue
                if geo:
                    row = dict(type="Feature", properties=row, geometry=geometry(feature["geometry"]))
            except (TypeError, KeyError, ValueError, OverflowError):
                skipped.append(oid)
                continue
            unmapped.update(codes)
            missing.update({"ManagedBy", "Description"} - attrs.keys())
            rows[oid] = row
    warning = WARNING if candidates else "None listed. Coverage and access unknown. " + WARNING
    if literal:
        warning += " Broad search exceeded the limit. Only literal spelling matches are shown, ignoring case."
    if missing:
        warning += " Some segments omitted " + ", ".join(sorted(missing)) + ". Check source conditions."
    if skipped:
        message = f"Skipped {len(skipped)} malformed segment IDs {skipped}."
        if not rows:
            raise ValueError(message + " Cannot verify matches.")
        warning += " Partial result. " + message
    if candidates and not rows:
        raise InvalidInput("Candidate names did not match. Check the name or narrow the box.")
    if now - datetime.fromisoformat(edited.replace("Z", "+00:00")) > timedelta(days=65):
        warning = "Layer over 65 days old. " + warning
    unmapped_list = sorted(unmapped)
    if unmapped_list:
        warning += " Includes unmapped source domain values kept verbatim: " + ", ".join(unmapped_list) + "."
    meta = provenance(LAYER, OWNER, licence="CC BY 4.0 with exceptions. Check contributor terms.", latest_data=edited)
    meta.update(total=len(rows), candidates=candidates, skipped_count=len(skipped), skipped_ids=skipped,
                returned=len(rows), paging_complete=True, warning=warning,
                unmapped_codes=unmapped_list,
                attribution="Credit the Outdoor Access Commission and the named DataSupplier for each segment.")
    records = [rows[k] for k in sorted(rows)]
    return geojson_envelope(records, meta) if geo else result_envelope(records, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="substring of a track name or main trail, including macrons")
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
            print(f"{OWNER} | {LAYER} | {meta['total']} segments, all batches")
            print(f"Layer edit {meta['latest_data']} | retrieved {meta['retrieved_at']} | {meta['licence']}")
            print(meta["warning"])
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
