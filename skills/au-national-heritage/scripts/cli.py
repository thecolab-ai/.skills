#!/usr/bin/env python3
"""Find public place records in Australia's National Heritage List layer."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.parse import parse_qsl, urlsplit
import unicodedata
import re
import html

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "gis.environment.gov.au"
URL = "https://" + HOST + "/gispubmap/rest/services/ogc_services/National_Heritage_List/FeatureServer/0"
QUERY = URL + "/query?where=1%3D1&"
FIELDS = "OBJECTID,PLACE_ID,NAME,CLASS,STATUS,STATE,UPDATED,REGISTER_DATE,URL"
OWNER = "Australian Government Department of the Environment"
LICENCE = "Department of the Environment, 2016. Layer reuse terms unspecified."
STATES = "ACT NSW NT QLD SA TAS VIC WA EXT".split()
STATE_NAMES = {
    "australian capital territory": "ACT", "new south wales": "NSW", "northern territory": "NT",
    "queensland": "QLD", "south australia": "SA", "tasmania": "TAS", "victoria": "VIC",
    "western australia": "WA",
}
KINDS = ["Historic", "Natural", "Indigenous"]
NOTE = ("Public map records only. Read the status for each place. Nominations can appear alongside listings. "
        "Newest feature update is not a currency guarantee. No boundaries or confidential locations.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def unique_fields(pairs):
    # A second field can silently replace a populated result with an empty one.
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return fields


def request_key(url):
    parts = urlsplit(url)
    query = sorted(parse_qsl(parts.query, keep_blank_values=True, errors="strict"))
    return parts.scheme, parts.netloc, parts.path.removesuffix("/"), query


def state_code(text):
    key = plain(text)
    return STATE_NAMES.get(key, key.upper())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def require(ok):
    if not ok:
        raise ValueError("Incomplete, inconsistent or changed National Heritage List layer")


def valid_label(value):
    return (isinstance(value, str) and value.strip() and "\ufffd" not in value
            and all(c.isprintable() or unicodedata.category(c) == "Zs" for c in value))


def stamp(value):
    require(type(value) is int and value % 86400000 == 0)
    day = datetime.fromtimestamp(value // 1000, timezone.utc).date()
    require(day <= datetime.now(timezone.utc).date())
    return day.isoformat()


def parse(index, data, skipped=None):
    if skipped is None:
        skipped = []
    for response in (index, data):
        require("error" not in response and response["objectIdFieldName"] == "OBJECTID"
                and response.get("exceededTransferLimit", False) is False)
    ids = index["objectIds"]
    # A query matching no objects returns null IDs and omits the field schema.
    if ids is None:
        require(set(index) == {"objectIdFieldName", "objectIds"} and data == {
            "objectIdFieldName": "OBJECTID", "globalIdFieldName": "", "geometryType": "esriGeometryPolygon",
            "spatialReference": {"wkid": 102100, "latestWkid": 3857}, "features": []})
        return []
    require(isinstance(ids, list) and ids and all(type(i) is int and i > 0 for i in ids))
    remaining = set(ids)
    require(isinstance(data["features"], list) and len(remaining) == len(ids) == len(data["features"]))
    fields = {f["name"]: f["type"] for f in data["fields"]}
    # URL is supplemental. The original eight fields suffice for a place lookup.
    require(set(fields) - {"URL"} == set(FIELDS.split(",")) - {"URL"})
    require(fields["UPDATED"] == fields["REGISTER_DATE"] == "esriFieldTypeDate")
    require("URL" not in fields or fields["URL"] == "esriFieldTypeString")
    places = {}
    conflicts = set()
    for feature in data["features"]:
        a = feature.get("attributes") if isinstance(feature, dict) else None
        if not isinstance(a, dict) or a.get("OBJECTID") is None:
            continue
        oid = a["OBJECTID"]
        # A supplied ID outside the independent index invalidates the response.
        require(type(oid) is int and oid in remaining)
        remaining.remove(oid)
        try:
            key = a["PLACE_ID"]
            require(type(key) is int and key > 0)
            for label in ("NAME", "STATUS", "CLASS", "STATE"):
                require(valid_label(a[label]))
            require(a["CLASS"] in KINDS and a["STATE"] in STATES)
            date = None if a["REGISTER_DATE"] is None else stamp(a["REGISTER_DATE"])
            updated = stamp(a["UPDATED"])
        except (ValueError, KeyError, TypeError, OSError, OverflowError):
            name = a.get("NAME")
            skipped.append(f"OBJECTID {oid} ({name if valid_label(name) else 'unknown place'})")
            continue
        link = a.get("URL") if "URL" in fields else None
        if not isinstance(link, str) or not re.fullmatch(r"https://www[.]dcceew[.]gov[.]au/[A-Za-z0-9/-]+", link):
            link = None
        attributes = dict(place_id=key, name=a["NAME"].strip(), heritage_class=a["CLASS"],
                          place_status=a["STATUS"].strip(), register_date=date)
        place = places.setdefault(key, dict(attributes, features=[], source_links=[]))
        if any(place[k] != value for k, value in attributes.items()):
            conflicts.add(key)
        if link and link not in place["source_links"]:
            place["source_links"].append(link)
        place["features"].append(dict(state=a["STATE"], updated=updated, object_id=oid))
    # Length and uniqueness were checked above. Missing objects can be named
    # from the independent ID index even if their attributes are unreadable.
    skipped.extend(f"OBJECTID {oid} (missing attributes or ID)" for oid in sorted(remaining))
    # Never choose between conflicting place statuses by input order.
    for key in sorted(conflicts):
        place = places.pop(key)
        skipped.extend(f"OBJECTID {f['object_id']} (conflicting place {key})" for f in place["features"])
    require(places)
    for place in places.values():
        place["features"].sort(key=lambda row: row["object_id"])
        place["states"] = sorted({row["state"] for row in place["features"]})
    return sorted(places.values(), key=lambda row: (row["name"].casefold(), row["place_id"]))


def get(params):
    url = QUERY + params + "&f=json"
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=500000,
                                        accept="application/json,*/*", expect_json=True)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the requested resource or parameters")
    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
        raise ValueError(f"ArcGIS rejected the query ({code})")
    return data


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="part of a published place name")
    parser.add_argument("--id", type=int, help="exact place ID")
    parser.add_argument("--state", choices=STATES, type=state_code)
    parser.add_argument("--kind", choices=KINDS, type=lambda text: plain(text).title())
    parser.add_argument("--listed", action="store_true", help="only rows labelled Listed place")
    parser.add_argument("--json", action="store_true")
    retry = None
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = plain(args.name) if args.name is not None else None
        if term == "" or (args.id is not None and args.id < 1):
            raise Invalid("Supply a nonblank name or positive place ID")
        index = get("returnIdsOnly=true")
        skipped = []
        rows = parse(index, get("outFields=" + FIELDS + "&returnGeometry=false"), skipped)
        latest = max((f["updated"] for r in rows for f in r["features"]), default=None)
        matches = [r for r in rows if (not term or term in plain(r["name"]))
                   and (not args.id or args.id == r["place_id"])
                   and (not args.kind or args.kind == r["heritage_class"])
                   and (not args.state or args.state in r["states"])
                   and (not args.listed or r["place_status"] == "Listed place")]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=latest)
        meta.update(total_places=len(rows), returned=len(matches), total_features=len(index["objectIds"] or []),
                    paging_finished=True, note=NOTE)
        if skipped:
            meta.update(skipped_count=len(skipped), skipped_records=skipped)
            meta["note"] += f" Partial layer. Skipped {len(skipped)} features: " + ", ".join(skipped)
            if not matches:
                raise ValueError(meta["note"])
        if not rows:
            meta["note"] += " No places listed. Heritage status unknown."
        elif not matches:
            raise Invalid("No matching public map records. Wider heritage status unknown.")
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        code, message = 6, f"Could not verify heritage records ({exc})"
    return error_envelope(code, message, meta, retry_after=retry)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL)
        print(f"{m['returned']}/{m['total_places']} places in {m['total_features']} features",
              "latest layer record", m.get("latest_data") or "unknown", "retrieved", m["retrieved_at"])
        print(m["note"])
        for row in data["results"]:
            print(row["place_id"], row["name"], row["heritage_class"], row["place_status"],
                  "register date " + (row["register_date"] or "unknown"),
                  ", ".join(f"{r['state']} updated {r['updated']}" for r in row["features"]),
                  *row["source_links"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
