#!/usr/bin/env python3
"""Read the national Medicare Urgent Care Clinic map layer."""
import html
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "services5.arcgis.com"
LAYER = "https://services5.arcgis.com/OvOcYIrJnM97ABBA/ArcGIS/rest/services/Medicare_Urgent_Care_Clinics/FeatureServer/0"
PAGE = "https://www.health.gov.au/find-a-medicare-ucc"
OWNER = "Department of Health, Disability and Ageing"
LICENCE = "Medicare Urgent Care Clinics, CC BY 4.0. Filtered and reformatted."
STATES = ("ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA")
NOTE = ("Directory only. Layer edit time does not establish when a clinic was verified. "
        "Current operation, hours, availability and wait times unknown.")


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


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def search_key(value, *, literal=False):
    return plain(re.sub(r"/" if literal else r"[/(),]", " ", value or ""))


def fetch(path):
    data = fetch_json(LAYER + path, allowed_hosts=[HOST], timeout=12, max_bytes=1_000_000)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked("Directory access denied or rate limited")
        if isinstance(code, int) and code >= 500:
            raise nzfetch.FetchError("ArcGIS directory unavailable")
    if (not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit", False) is not False
            or "nextRecord" in data or "next" in data):
        raise ValueError("Unavailable or incomplete map layer")
    return data


def required(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing clinic details")
    return value.strip()


def empty_page(page):
    # Empty ArcGIS pages may retain their normal schema or only ID metadata.
    if page.get("features") != [] or page.get("exceededTransferLimit", False) is not False:
        return False
    fields = ("OBJECTID", "Clinic_Name", "Address", "State")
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
        return "spatialReference" in page
    expected = {"objectIdFieldName": "OBJECTID", "globalIdFieldName": "",
                "uniqueIdField": {"name": "OBJECTID", "isSystemMaintained": True}}
    return metadata == expected and metadata["uniqueIdField"]["isSystemMaintained"] is True


def clinics(ids, data):
    expected = ids["objectIds"]
    if (ids["objectIdFieldName"] != "OBJECTID" or not isinstance(expected, list)
            or any(type(v) is not int for v in expected)
            or len(expected) != len(set(expected))):
        raise ValueError("Incomplete object ID list")
    if not expected:
        if set(ids) - {"objectIdFieldName", "objectIds", "exceededTransferLimit"} or not empty_page(data):
            raise ValueError("Unverified empty clinic layer")
        return [], [], [], []
    if data["spatialReference"]["wkid"] != 4326 or not isinstance(data["features"], list) or len(data["features"]) != len(expected):
        raise ValueError("Incomplete clinic list or unexpected coordinate system")
    remaining = set(expected)
    records, issues, skipped, missing_practice = [], [], [], []
    for feature in data["features"]:
        attrs = feature.get("attributes") if isinstance(feature, dict) else None
        if not isinstance(attrs, dict) or type(attrs.get("OBJECTID")) is not int:
            continue  # Unmatched index IDs are reported below.
        oid = attrs["OBJECTID"]
        if oid not in remaining:
            raise ValueError("Clinic IDs do not match index")
        remaining.remove(oid)
        try:
            name = required(attrs["Clinic_Name"])
            address = required(attrs["Address"])
            state = required(attrs["State"])
            point = feature["geometry"]
            lon, lat = point["x"], point["y"]
            if (state not in STATES or "medicare" not in name.casefold()
                    or not (110 <= lon <= 155 and -45 <= lat <= -9)):
                raise ValueError("Invalid clinic details")
        except (KeyError, TypeError, ValueError):
            skipped.append(f'ID {oid} {attrs.get("Clinic_Name") or "unnamed"}')
            continue
        practice = attrs.get("Practice")
        if "Practice" not in attrs or (practice is not None and not isinstance(practice, str)):
            missing_practice.append(str(oid))
            practice = None
        practice = (practice or "").strip() or None
        website = attrs.get("EXTERNAL_LINK_ClinicWebsite")
        if isinstance(website, str):
            website = website.strip() or None
        if website is not None:
            try:
                url = urlsplit(required(website))
                if (url.scheme not in ("http", "https") or not url.hostname or url.username is not None
                        or url.port == 0 or re.search(r"[\s\\\x00-\x1f]", website)):
                    raise ValueError("Invalid clinic website")
            except ValueError:
                website = None
                issues.append(f"Unverified website for {name} (ID {oid})")
        records.append(dict(name=name, practice=practice, address=address, state=state, website=website,
                            longitude=lon, latitude=lat))
    skipped.extend(f"ID {oid} (unreadable ID)" for oid in sorted(remaining))
    if expected and not records:
        raise ValueError("No readable clinic records")
    return records, issues, skipped, missing_practice


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="Part of the clinic name, practice or address")
    parser.add_argument("--state", choices=STATES, type=str.upper)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(LAYER, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        query = search_key(args.query or "")
        # A punctuation-only fragment such as "(" used to find bracketed names.
        literal = args.query is not None and not query
        if literal:
            query = search_key(args.query, literal=True)
        search_fields = ("name", "address") if literal else ("name", "practice", "address")
        if (args.query is not None and not query) or not (query or args.state or args.bbox):
            raise Invalid("Supply text, --state or --bbox")
        if not 1 <= args.limit <= 200:
            raise Invalid("Limit must be 1 to 200")
        info = fetch("?f=json")
        stamp = info["editingInfo"]["dataLastEditDate"]
        if info["name"] != "MUCC_WEBSERVICE_AUST" or type(stamp) is not int:
            raise ValueError("Unknown map layer or data timestamp")
        updated = datetime.fromtimestamp(stamp / 1000, timezone.utc)
        now = datetime.now(timezone.utc)
        if updated > now or updated.year < 2023:
            raise ValueError("Invalid layer edit date")
        ids = fetch("/query?where=1%3D1&returnIdsOnly=true&f=json")
        page = fetch("/query?where=1%3D1&outFields=*&outSR=4326&f=json")
        rows, issues, skipped, missing_practice = clinics(ids, page)
        matches = []
        for r in rows:
            if args.state and r["state"] != args.state:
                continue
            if not any(query in search_key(r[k], literal=literal) for k in search_fields):
                continue
            if args.bbox:
                west, south, east, north = args.bbox
                if not (west <= r["longitude"] <= east and south <= r["latitude"] <= north):
                    continue
            matches.append(r)
        if missing_practice:
            issues.append("Incomplete practice names for clinic IDs " + ", ".join(missing_practice))
        if skipped:
            issues.append(f"Skipped {len(skipped)} clinics: " + ", ".join(skipped))
        warning = ". ".join(issues)
        meta.update(skipped_count=len(skipped), skipped=skipped)
        if not matches and (skipped or (query and not literal and missing_practice)):
            return error_envelope(6, "Cannot rule out matches. " + warning, meta)
        if rows and not matches:
            raise Invalid("No matching clinic listing. Current services unknown." + (" " + warning if warning else ""))
        kept = sorted(matches, key=lambda x: (x["state"], x["name"]))[:args.limit]
        meta.update(provenance(LAYER, OWNER, licence=LICENCE, latest_data=updated.isoformat(timespec="milliseconds")))
        meta.update(source_page=PAGE, total_clinics=len(rows), matched=len(matches), returned=len(kept),
                    paging_complete=True, partial=len(matches) != len(kept), note=NOTE,
                    latest_data_meaning="Last edit to layer data (UTC)")
        if not rows:
            meta["note"] += " No clinics listed. Current services unknown."
        if warning:
            meta.update(partial=True, warning=warning)
        if args.format == "geojson":
            return geojson_envelope([dict(type="Feature", properties=r,
                                          geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                     for r in kept], meta)
        return result_envelope(kept, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, OverflowError) as exc:
        return error_envelope(6, f"Clinic directory unavailable: {exc}", meta)


def main(argv):
    result = run(argv)
    meta = result["meta"]
    if any(v in ("--json", "--format") or v.startswith("--format=") for v in argv):
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], PAGE, file=sys.stderr)
    else:
        print(OWNER, PAGE, "retrieved", meta["retrieved_at"])
        print(LICENCE, "Layer last edited", meta["latest_data"])
        print(meta["returned"], "of", meta["matched"], "matches.", meta["note"])
        if meta.get("warning"):
            print(meta["warning"])
        for row in result["results"]:
            print(row["name"], row["practice"] or "practice unknown", row["address"],
                  row["website"] or "website unknown", sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
