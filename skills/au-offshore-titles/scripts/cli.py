#!/usr/bin/env python3
"""Read Australian offshore petroleum and greenhouse gas titles."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import math
import sys
from urllib.parse import unquote, urlencode

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import re
import unicodedata
import nzfetch  # noqa: E402

HOST = "gis.spatial.nopta.gov.au"
ROOT = f"https://{HOST}/gis/rest/services/Public/Titles_and_Permits/FeatureServer/0"
OWNER = "National Offshore Petroleum Titles Administrator"
LICENCE = "© Commonwealth of Australia (Department of Industry) 2026. NOPTA website CC BY 4.0 with exceptions."
FIELDS = ("OBJECTID,Title,TitleType,Status,TitleHold,BasinName,FieldName,ExpiryDate,GrantDate,"
          "LastReDate,NumberOfRenewals,AreaKM2,NEATS_Links")
WARNING = ("Map update time unknown. Status and expiry as mapped, including past dates. "
           "Legal currency unverified. Check the NEATS register.")
PAGE = 100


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


def fetch(params):
    url = f"{ROOT}/query?" + urlencode(params)
    data = nzfetch.fetch_json(url, timeout=18, max_bytes=8_000_000, allowed_hosts={HOST})
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit"):
        raise ValueError("ArcGIS error or truncated layer")
    return data


def identifiers(params):
    data = fetch(dict(params, f="json", returnIdsOnly="true"))
    if data.get("objectIdFieldName") != "OBJECTID" or "objectIds" not in data:
        raise ValueError("Missing title IDs")
    ids = data["objectIds"]
    if ids is None:
        return []
    if not isinstance(ids, list) or not all(type(k) is int for k in ids) or len(set(ids)) != len(ids):
        raise ValueError("Invalid or repeated title ID")
    return sorted(ids)


def valid_polygon(polygon):
    if not isinstance(polygon, list) or not polygon:
        return False
    for ring in polygon:
        if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
            return False
        for p in ring:
            if (not isinstance(p, list) or len(p) != 2 or not all(type(v) in (float, int) for v in p)
                    or not (100 < p[0] < 160 and -48 < p[1] < -7)):
                return False
    return True


def day(value):
    if type(value) is int and value % 86400000 == 0:
        try:
            return datetime.fromtimestamp(value // 1000, timezone.utc).date().isoformat()
        except (OverflowError, OSError, ValueError):
            pass
    return None


def record(item):
    attrs = item["properties"]
    row = dict(objectid=attrs["OBJECTID"])
    unknown = []
    for field, key in (("Title", "title"), ("TitleType", "title_type"), ("Status", "title_status"),
                       ("TitleHold", "holders"), ("BasinName", "basin"), ("FieldName", "field")):
        raw = attrs.get(field)
        row[key] = raw.strip() or None if isinstance(raw, str) and "\ufffd" not in raw else None
        if row[key] is None and (key not in ("basin", "field") or field not in attrs or raw is not None):
            unknown.append(key)
    if not row["title"]:
        raise ValueError("Missing title number")
    for field, key in (("GrantDate", "initial_grant"), ("LastReDate", "last_renewal"), ("ExpiryDate", "expiry")):
        row[key] = day(attrs.get(field))
        if not row[key] and (field not in attrs or attrs[field] is not None or key == "initial_grant"):
            unknown.append(key)
    count = attrs.get("NumberOfRenewals")
    row["renewals"] = count if type(count) is int and count >= 0 else None
    area = attrs.get("AreaKM2")
    row["area_km2"] = area if type(area) in (int, float) and 0 < area < math.inf else None
    link = attrs.get("NEATS_Links")
    prefix = "https://public.neats.nopta.gov.au/Open/Title?titleNumber="
    row["neats_url"] = link if isinstance(link, str) and link.startswith(prefix) and (
        unquote(link[len(prefix):]) == row["title"]) else None
    geometry = item.get("geometry")
    row["geometry"] = None
    if isinstance(geometry, dict) and geometry.get("type") in ("Polygon", "MultiPolygon"):
        coords = geometry.get("coordinates")
        polys = [coords] if geometry["type"] == "Polygon" else coords
        if isinstance(polys, list) and polys and all(valid_polygon(p) for p in polys):
            row["geometry"] = geometry
    if row["geometry"] is None:
        unknown.append("geometry")
    for key in ("neats_url", "area_km2", "renewals"):
        if row[key] is None:
            unknown.append(key)
    return dict(row, unknown=unknown)


def query(args):
    title = args.title.strip().casefold() if args.title is not None else None
    basin = plain(args.basin) if args.basin is not None else None
    if title == "" or basin == "":
        raise Invalid("Empty title number or basin")
    params = {"where": "1=1"}
    if args.bbox:
        params.update(geometry=",".join(map(str, args.bbox)), geometryType="esriGeometryEnvelope",
                      inSR=4326, spatialRel="esriSpatialRelIntersects")
    ids = identifiers(params)
    if not ids and not args.bbox:
        raise ValueError("Unexpected empty national map")
    records, skipped, issues = [], [], []
    for offset in range(0, len(ids), PAGE):
        batch = ids[offset:offset+PAGE]
        page = fetch(dict(params, f="geojson", objectIds=",".join(map(str, batch)),
                          outFields=FIELDS, outSR=4326))
        features = page.get("features")
        if page.get("type") != "FeatureCollection" or not isinstance(features, list):
            raise ValueError("Missing title features")
        groups = {key: [] for key in batch}
        for pos, item in enumerate(features, offset+1):
            attrs = item.get("properties") if isinstance(item, dict) else None
            key = attrs.get("OBJECTID") if isinstance(attrs, dict) else None
            if type(key) is not int or key not in groups or item.get("id", key) != key:
                issues.append(dict(position=pos, reason="Unexpected or inconsistent ID"))
                continue
            groups[key].append(item)
        for key, items in groups.items():
            if len(items) != 1:
                issue = dict(objectid=key, reason="Duplicate feature" if items else "Missing feature")
                issues.append(issue)
                skipped.append(issue)
                continue
            try:
                row = record(items[0])
            except ValueError as exc:
                skipped.append(dict(objectid=key, reason=str(exc)))
                continue
            if title and title != row["title"].casefold():
                continue
            if basin and not row["basin"]:
                skipped.append(dict(objectid=key, title=row["title"], reason="Unknown basin"))
                continue
            if not basin or basin in plain(row["basin"]):
                records.append(row)
    if not records:
        if issues or any(i["reason"] != "Unknown basin" for i in skipped):
            raise ValueError("No verifiable matches in incomplete title data")
        raise Invalid(f"No matching mapped offshore titles ({len(skipped)} without a readable basin)")
    latest = max((r[k] for r in records for k in ("initial_grant", "last_renewal") if r[k]), default=None)
    meta = provenance(ROOT, OWNER, licence=LICENCE, latest_data=latest)
    for row in records:
        row["expiry_before_retrieval_date"] = row["expiry"] < meta["retrieved_at"][:10] if row["expiry"] else None
    meta.update(total=len(records), returned=len(records), candidates=len(ids), warning=WARNING,
                skipped_count=len(skipped), skipped=skipped, page_issues=issues, paging_complete=not issues,
                partial=bool(skipped or issues or any(r["unknown"] for r in records)))
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", geometry=r.pop("geometry"), properties=r)
                                 for r in records], meta)
    return result_envelope(records, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--title", help="Exact title number")
    parser.add_argument("--basin", help="Part of a basin name")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv)

    def fail(code, message, retry=None):
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(ROOT, OWNER, licence=LICENCE), retry_after=retry)))
        else:
            print(f"au-offshore-titles: {message} ({ROOT})", file=sys.stderr)
        return code

    try:
        data = query(parser.parse_args(argv))
    except Invalid as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return fail(6, f"Cannot verify offshore titles: {exc}")
    if machine:
        print(json.dumps(data))
    else:
        meta = data["meta"]
        print("{returned} matches | {candidates} candidates | paging complete {paging_complete}".format(**meta))
        print(WARNING)
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], meta["skipped"], meta["page_issues"])
        for row in data["results"]:
            print(("{title} | {title_type} | {title_status} | {basin} | field {field} | {area_km2} km²"
                   " | granted {initial_grant} | last renewed {last_renewal} ({renewals} renewals)"
                   " | expiry {expiry}").format(**{k: v if v is not None else "unknown" for k, v in row.items()}),
                  "(past date)" if row["expiry_before_retrieval_date"] else "")
            print(" ", row["holders"] or "holders unknown", row["neats_url"] or "link unknown")
            if row["unknown"]:
                print("  Unknown:", ", ".join(row["unknown"]))
        print(LICENCE)
        print("Retrieved", meta["retrieved_at"], ROOT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
