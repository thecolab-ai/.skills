#!/usr/bin/env python3
"""Search Roads ACT road and footpath plans by location and Canberra day."""
import unicodedata
from collections import Counter
import argparse
import html
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import json
from urllib.parse import parse_qs, urlsplit
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

HOST = "services1.arcgis.com"
BASE = f"https://{HOST}/E5n4f1VY84i0xSjy/arcgis/rest/services/"
OWNER = "Transport Canberra and City Services - Roads ACT"
LAYERS = {
    "road": ("Road_Closures_public_view_HISTORICAL", "roadsClosed", "reasonRoadClosure", "", "CC BY-SA 4.0"),
    "footpath": ("Footpath_Closures_public_view", "footpathsClosed", "reasonFootpathClosure", "Footpath", "CC BY 4.0"),
}
NOTICE = ("Plan windows only. Read full text for daily hours, exceptions and affected sections. "
          "Points are approximate. No confirmation of current closure or access. "
          "Times Australia/Sydney (AEST/AEDT). Approval dates do not confirm freshness.")


def fetch_json(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=2_000_000,
                                        expect_json=True, accept="application/json,*/*")
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or query")
    return json.loads(body.decode("utf-8"))


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def layer(kind):
    return BASE + LAYERS[kind][0] + "/FeatureServer/0"


def fields(kind):
    _, location, reason, suffix, _ = LAYERS[kind]
    return ["objectid", "type", "suburb1", location, reason, "startTimeClosure" + suffix,
            "endTimeClosure" + suffix, "roadsApprovalTimestamp", "projectTitle"]


def query(kind):
    return layer(kind) + "/query?where=1%3D1&outFields=" + ",".join(fields(kind)) + "&outSR=4326&f=json"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    data = fetch_json(url)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    if ("error" in data or data.get("exceededTransferLimit", False) is not False
            or any(k in data for k in ("next", "nextPage", "nextRecord"))):
        raise ValueError("unavailable or incomplete layer")
    return data


def clean(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("missing plan text")
    text = re.sub(r"<br\.?\s*/?>", " | ", html.unescape(value), flags=re.I)
    text = " ".join(re.sub(r"</?b>", "", text, flags=re.I).split())
    if not text.strip("| "):
        raise ValueError("empty plan text")
    return text


def optional_text(value):
    try:
        return clean(value)
    except ValueError:
        return None


def instant(value, zone):
    if type(value) is not int or value < 1_000_000_000_000:
        raise ValueError("invalid plan timestamp")
    return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=value)).astimezone(zone)


def plans(data, count, kind, now, zone):
    if count == 0:
        identifiers = {"objectIdFieldName": "objectid", "globalIdFieldName": "globalid",
                       "uniqueIdField": {"name": "objectid", "isSystemMaintained": True}}
        if (any(data.get(k) != v for k, v in identifiers.items())
                or data["uniqueIdField"]["isSystemMaintained"] is not True):
            raise ValueError("Unrecognised empty plan response")
        # Live empty replies omit the schema. Check full schemas below when supplied.
        if data == dict(identifiers, features=[]):
            return [], []
    names = fields(kind)
    schema = {f["name"]: f["type"] for f in data["fields"]}
    expected = dict(zip(names, ["esriFieldTypeOID"] + ["esriFieldTypeString"] * 4 + ["esriFieldTypeDate"] * 3
                        + ["esriFieldTypeString"]))
    if "projectTitle" not in schema:
        del expected["projectTitle"]
    if (len(data["fields"]) != len(expected) or schema != expected or data["geometryType"] != "esriGeometryPoint"
            or data["spatialReference"]["wkid"] != 4326 or not isinstance(data["features"], list)
            or len(data["features"]) != count):
        raise ValueError("changed plan fields, reference system or count")
    rows, skipped = [], []
    ids = []
    for feature in data["features"]:
        attrs = feature.get("attributes") if isinstance(feature, dict) else None
        oid = attrs.get("objectid") if isinstance(attrs, dict) else None
        ids.append(oid if type(oid) is int and oid > 0 else None)
    counts = Counter(ids)
    for pos, (oid, feature) in enumerate(zip(ids, data["features"]), 1):
        if oid is None or counts[oid] > 1:
            skipped.append(f"feature {pos}" if oid is None else f"{oid} (duplicate, feature {pos})")
            continue
        a = feature["attributes"]
        try:
            geometry = feature["geometry"]
            x, y = geometry["x"], geometry["y"]
            if (type(x) not in (int, float) or type(y) not in (int, float)
                    or not (148 < x < 151 and -36.1 < y < -34.9)):
                raise ValueError("invalid plan point")
            start, end, approval = [instant(a[k], zone) for k in names[5:8]]
            if end.timestamp() <= start.timestamp() or approval > now:
                raise ValueError("invalid window or future approval")
            rows.append(dict(object_id=oid, activity=clean(a["type"]), suburb=clean(a["suburb1"]),
                             project_title=optional_text(a.get("projectTitle")) if "projectTitle" in schema else None,
                             closure_text=clean(a[names[3]]), reason=optional_text(a.get(names[4])),
                             starts_at=start.isoformat(), ends_at=end.isoformat(), roads_approval=approval.isoformat(),
                             past_window=end <= now, longitude=x, latitude=y))
        except (ValueError, KeyError, TypeError, OverflowError):
            skipped.append(str(oid))
    if count and not rows:
        raise ValueError(f"No verifiable plans. Skipped {len(skipped)}: " + ", ".join(skipped))
    return sorted(rows, key=lambda r: (r["starts_at"], r["object_id"])), skipped


def search_key(value):
    return plain(value).replace("_", "").replace(" ", "")


def lookup(args):
    zone = ZoneInfo("Australia/Sydney")
    if any(v is not None and not search_key(v.strip()) for v in (args.street, args.suburb)):
        raise Invalid("use nonblank filters")
    if args.date is not None:
        try:
            day = datetime.strptime(args.date, "%Y-%m-%d").replace(tzinfo=zone)
            tomorrow = day + timedelta(days=1)
        except (ValueError, OverflowError) as exc:
            raise Invalid("use a valid date YYYY-MM-DD") from exc
    kind = args.kind
    summary = fetch(layer(kind) + "/query?where=1%3D1&returnCountOnly=true&f=json")
    if summary.get("count") == 0 and set(summary) != {"count"}:
        raise ValueError("Unexpected plan count response")
    count = summary["count"]
    if type(count) is not int or not 0 <= count <= 2000:
        raise ValueError("invalid or oversized layer")
    url = query(kind)
    rows, skipped = plans(fetch(url), count, kind, datetime.now(timezone.utc), zone)
    selected = []
    for r in rows:
        if args.street and search_key(args.street.strip()) not in search_key(r["closure_text"]):
            continue
        if args.suburb and search_key(args.suburb.strip()) != search_key(r["suburb"]):
            continue
        if args.date and (datetime.fromisoformat(r["starts_at"]) >= tomorrow
                          or datetime.fromisoformat(r["ends_at"]) <= day):
            continue
        if args.bbox:
            w, s, e, n = args.bbox
            if not (w <= r["longitude"] <= e and s <= r["latitude"] <= n):
                continue
        selected.append(r)
    missing = [str(r["object_id"]) for r in rows if not r["reason"]]
    issues = ""
    if missing:
        issues += f" Unknown reasons ({len(missing)}) for plan IDs " + ", ".join(missing) + "."
    if skipped:
        issues += f" Skipped invalid plans ({len(skipped)}): " + ", ".join(skipped) + "."
    if not count:
        issues += " No plans listed. Current access unknown."
    latest = max((r["roads_approval"] for r in selected), key=datetime.fromisoformat, default=None)
    meta = provenance(url, OWNER, licence=LAYERS[kind][-1], latest_data=latest)
    meta.update(total=count, returned=len(selected), paging_complete=True, partial=True, warning=NOTICE + issues,
                skipped_count=len(skipped), skipped=skipped,
                date_basis="latest selected roads approval", kind=kind, overlap_date=args.date,
                past_windows=sum(r["past_window"] for r in selected))
    if count and not selected:
        if skipped:
            return error_envelope(6, "Cannot confirm a match." + issues, meta)
        return error_envelope(2, "No matching verified plan, conditions unknown." + issues, meta)
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", properties=r,
                                      geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                 for r in selected], meta)
    return result_envelope(selected, meta)


def display(result):
    m = result["meta"]
    print(OWNER, "|", m["returned"], "of", m["total"], m["kind"], "plans | retrieved", m["retrieved_at"])
    print(m["source_url"], m["licence"], m["warning"], sep="\n")
    for r in result["results"]:
        print(r["object_id"], r["suburb"], r["activity"], r["starts_at"], "to", r["ends_at"],
              "(past)" if r["past_window"] else "", "| roads approval", r["roads_approval"])
        if r["project_title"]:
            print("Project:", r["project_title"])
        print(r["closure_text"], "|", r["reason"] or "Reason unknown", "| WGS84", r["longitude"], r["latitude"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=LAYERS)
    parser.add_argument("--street")
    parser.add_argument("--suburb")
    parser.add_argument("--date", help="plan window overlaps this Canberra day YYYY-MM-DD")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv)
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = "network error: " if code in (4, 5) else "Cannot confirm conditions: "
        data = error_envelope(code, prefix + str(exc), provenance(layer("footpath" if "footpath" in argv else "road"), OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
