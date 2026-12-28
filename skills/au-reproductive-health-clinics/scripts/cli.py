#!/usr/bin/env python3
"""Find Australian perinatal mental health or endometriosis and pelvic pain clinics."""
import html
import argparse
from datetime import datetime, timezone
import json
from urllib.parse import parse_qsl, urlsplit
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Australian Government Department of Health, Disability and Ageing"
LICENCE = "Adapted from Department of Health, Disability and Ageing, CC BY 4.0"
BASE = "https://services5.arcgis.com/OvOcYIrJnM97ABBA/arcgis/rest/services/"
ITEMS = "https://www.arcgis.com/sharing/rest/content/items/"
PROGRAMS = {
    "perinatal": ("Perinatal_Mental_Health_Centres", "939ddcb462c04d96bffcb1de522478bc",
                  "Centre_Name", "STATE_NAME_2026", "Operational_Status"),
    "pelvic": ("Endometriosis_and_Pelvic_Pain_Clinics", "15bd35d39f134e7186becb5e9e8e22ad",
               "Clinic_Name", "State", "Category"),
}
STATES = {"NSW": "New South Wales", "VIC": "Victoria", "QLD": "Queensland", "NT": "Northern Territory",
          "SA": "South Australia", "WA": "Western Australia", "TAS": "Tasmania",
          "ACT": "Australian Capital Territory"}
WARNING = ("Published status only. Planned centres can have addresses. TBC means unconfirmed. "
           "Addresses and postcodes are unverified. Hours and appointment availability unknown.")


def check_url(url, final):
    # Keep duplicate parameters, but allow reordering and equivalent encodings.
    def endpoint(value):
        parts = urlsplit(value)
        return (parts.scheme, parts.netloc.lower().removesuffix(":443"), parts.path.removesuffix("/"),
                sorted(parse_qsl(parts.query, keep_blank_values=True)))

    if endpoint(url) != endpoint(final):
        raise ValueError("Redirect changed the source or query")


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


def read(url):
    body, _, final = nzfetch.fetch_bytes(url, timeout=15, max_bytes=1000000,
                                         allowed_hosts=["services5.arcgis.com", "www.arcgis.com"])
    check_url(url, final)
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError("Unexpected directory response")
    if "error" in data:
        if data["error"]["code"] in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked("Directory access denied or rate limited")
        raise nzfetch.FetchError("ArcGIS directory unavailable")
    if "next" in data or "nextRecord" in data:
        raise ValueError("Incomplete directory response")
    return data


def empty_page(page, fields):
    # Empty ArcGIS pages may retain their normal schema or only ID metadata.
    if page.get("features") != [] or page.get("exceededTransferLimit", False) is not False:
        return False
    if "fields" in page:
        if (not isinstance(page["fields"], list)
                or not set(fields).union({"OBJECTID"}).issubset({f["name"] for f in page["fields"]})):
            return False
    if "geometryType" in page and page["geometryType"] != "esriGeometryPoint":
        return False
    if "spatialReference" in page and type(page["spatialReference"]["wkid"]) is not int:
        return False
    metadata = {k: v for k, v in page.items() if k not in (
        "features", "exceededTransferLimit", "fields", "geometryType", "spatialReference")}
    if not metadata:
        return "fields" in page
    expected = {"objectIdFieldName": "OBJECTID", "globalIdFieldName": "",
                "uniqueIdField": {"name": "OBJECTID", "isSystemMaintained": True}}
    return metadata == expected and metadata["uniqueIdField"]["isSystemMaintained"] is True


def website(value):
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip()
    try:
        url = urlsplit(value)
        if (url.scheme in ("https", "http") and url.hostname and url.username is None and url.port != 0
                and not re.search(r"[\s\\\x00-\x1f]", value)):
            return value
    except ValueError:
        pass
    return None


def directory(program, layer, now):
    _, item, name, state, status = PROGRAMS[program]
    item_url = ITEMS + item + "?f=json"
    info = read(item_url)
    if (info["id"] != item or info["access"] != "public" or info["url"] + "/0" != layer
            or "Creative Commons Attribution (CC BY) 4.0" not in info["licenseInfo"]):
        raise ValueError("Unexpected dataset or licence")
    match = re.search(r"(?:dataset was published|as at) ([A-Za-z]+ [0-9]{4})\b", info["snippet"])
    if not match:
        raise ValueError("Missing publication month")
    stamp = datetime.strptime(match[1], "%B %Y")
    months = (now.year - stamp.year) * 12 + now.month - stamp.month
    if months < 0:
        raise ValueError("Future publication month")
    query = layer + "/query?where=1%3D1&"
    index = read(query + "returnIdsOnly=true&f=json")
    ids = index["objectIds"]
    if (index["objectIdFieldName"] != "OBJECTID" or not isinstance(ids, list)
            or len(ids) > 1000 or not all(type(i) is int for i in ids)
            or len(set(ids)) != len(ids) or index.get("exceededTransferLimit", False) is not False):
        raise ValueError("Invalid directory index")
    page = read(query + "outFields=%2A&returnGeometry=false&f=json")
    fields = {name, state, status, "Locality", "Address"}
    extra = {"partner": "Partner"} if program == "perinatal" else {
        "phn": "PHN_NAME23", "phn_code": "PHN_CODE23", "postcode": "Postcode"}
    if not ids:
        if set(index) - {"objectIdFieldName", "objectIds", "exceededTransferLimit"} or not empty_page(page, fields):
            raise ValueError("Unverified empty directory")
    elif (not isinstance(page["features"], list)
          or len(page["features"]) != len(ids)
          or not fields.union({"OBJECTID"}).issubset({f["name"] for f in page["fields"]})
          or page.get("exceededTransferLimit", False) is not False):
        raise ValueError("Changed fields or incomplete page")
    rows, skipped = [], []
    incomplete = set()
    remaining = set(ids)
    for feature in page["features"]:
        a = feature.get("attributes") if isinstance(feature, dict) else None
        if not isinstance(a, dict) or type(a.get("OBJECTID")) is not int:
            continue  # Report unmatched index IDs after checking the whole page.
        oid = a["OBJECTID"]
        if oid not in remaining:
            raise ValueError("Unexpected or duplicate record ID")
        remaining.remove(oid)
        if (not all(isinstance(a.get(k), str) and a[k].strip() for k in fields)
                or a[state] not in (STATES if program == "pelvic" else STATES.values())):
            skipped.append(f'#{oid} {a.get(name) or "unnamed"}')
            continue
        code = a[state] if program == "pelvic" else next(k for k, v in STATES.items() if v == a[state])
        details = {}
        for key, field in extra.items():
            value = a.get(field)
            if field not in a or (value is not None and not isinstance(value, str)):
                incomplete.add(field)
                value = None
            details[key] = (value or "").strip() or None
        if program == "pelvic":
            details["website"] = website(a.get("Website"))
        rows.append(dict(record_id=oid, name=a[name].strip(), state=code, locality=a["Locality"].strip(),
                         address=a["Address"].strip(), published_status=a[status].strip(), **details))
    skipped.extend(f"#{oid} unreadable ID" for oid in sorted(remaining))
    if ids and not rows:
        raise ValueError("Incomplete or unreadable directory")
    meta = provenance(layer, OWNER, licence=LICENCE, latest_data=stamp.strftime("%Y-%m"))
    meta.update(program=program, source_item=item_url, listed=len(ids), paging_complete=True,
                skipped_count=len(skipped), skipped=skipped, partial=bool(skipped), warning=WARNING)
    if incomplete:
        meta["partial"] = True
        meta["warning"] += " Incomplete search fields: " + ", ".join(sorted(incomplete)) + "."
    if months >= 6:
        meta["warning"] += " Directory month at least six months old. Listings may be stale."
    return rows, meta


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("program", choices=PROGRAMS, metavar="perinatal|pelvic")
    parser.add_argument("--state", choices=STATES, type=str.upper)
    parser.add_argument("--find", help="Name, locality, address, partner, postcode or full PHN name/code")
    parser.add_argument("--json", action="store_true")
    layer = BASE
    try:
        args = parser.parse_args(argv)
        layer = BASE + PROGRAMS[args.program][0] + "/FeatureServer/0"
        term = plain(args.find or "")
        if args.find is not None and not term:
            raise Invalid("Enter nonblank search text")
        rows, meta = directory(args.program, layer, now or datetime.now(timezone.utc))
        matches = [r for r in rows if (not args.state or args.state == r["state"])
                   and (any(term in plain(r.get(k)) for k in ("name", "locality", "address", "partner", "postcode"))
                        or term in (plain(r.get("phn")), plain(r.get("phn_code"))))]
        meta.update(total=len(matches), returned=len(matches))
        if not rows:
            meta["warning"] += " No clinics listed. Availability unknown."
        elif not matches:
            if meta["skipped_count"] or (term and meta["partial"]):
                return error_envelope(6, "No readable matches. Some clinics could not be checked.", meta)
            return error_envelope(2, "No matching listing in this program. Availability unknown.", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 6 if isinstance(exc, nzfetch.UnexpectedReply) else 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(layer, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Could not verify the clinic directory. {exc}"
    return error_envelope(code, message, provenance(layer, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", ""), m["source_url"], file=sys.stderr)
    else:
        print("{returned} of {listed} {program} listings | {latest_data} | retrieved {retrieved_at}".format(**m))
        print(m["warning"])
        if m["skipped_count"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            line = "#{record_id} {name} | {published_status} | {locality}, {state} | {address}".format(**r)
            if "partner" in r:
                print(line, "| Partner", r["partner"] or "unknown")
            else:
                print(line, "| Postcode", r["postcode"] or "unknown", "| PHN", r["phn"] or "unknown",
                      r["phn_code"] or "", "|", r["website"] or "website unknown")
        print(LICENCE, m["source_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
