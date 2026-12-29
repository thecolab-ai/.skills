#!/usr/bin/env python3
"""Search the Australian Government declared hospital maps."""
import html
import argparse
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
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
LAYERS = {
    "public": ("Declared_Public_Hospitals", "993306f6a3f948b4a8224f54b0e1944a"),
    "private": ("Declared_Private_Hospitals", "07a4bd1c78a94411adb7ede33f02053e"),
}
STATES = ("NSW", "VIC", "QLD", "NT", "SA", "WA", "TAS", "ACT")
FIELDS = {"name": "DRVD_HSPTL_NM", "hospital_type": "HSPTL_TYP", "street": "DRVD_HSPTL_STREET",
          "suburb": "DRVD_HSPTL_SUBRB_NM", "state": "HSPTL_ST", "postcode": "HSPTL_PCDE_CD"}
REGISTER = "https://www.health.gov.au/resources/publications/list-of-declared-hospitals"
WARNING = ("Dated map listings. A hospital may appear in both layers. Addresses may be outdated. "
           "Current declaration, insurer agreements, benefits and services unknown.")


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


def search_key(value):
    return plain(re.sub(r"[./()]", " ", value))


def literal_key(value):
    return plain(value.replace("/", " "))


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


def directory(sector, layer, now):
    _, item = LAYERS[sector]
    item_url = ITEMS + item + "?f=json"
    info = read(item_url)
    if (info["id"] != item or info["access"] != "public" or info["url"] + "/0" != layer
            or "Creative Commons Attribution (CC BY) 4.0" not in info["licenseInfo"]):
        raise ValueError("Unexpected dataset or licence")
    match = re.search(r"as at ([A-Za-z]+ [0-9]{4})\b", info["snippet"])
    if not match:
        raise ValueError("Missing map month")
    stamp = datetime.strptime(match[1], "%B %Y")
    months = (now.year - stamp.year) * 12 + now.month - stamp.month
    if months < 0:
        raise ValueError("Future map month")
    query = layer + "/query?where=1%3D1&"
    index = read(query + "returnIdsOnly=true&f=json")
    ids = index["objectIds"]
    if (index["objectIdFieldName"] != "OBJECTID" or not isinstance(ids, list)
            or not 0 <= len(ids) <= 2000 or not all(type(i) is int for i in ids)
            or len(set(ids)) != len(ids) or index.get("exceededTransferLimit", False) is not False):
        raise ValueError("Invalid directory index")
    page = read(query + "outFields=%2A&returnGeometry=false&f=json")
    fields = set(FIELDS.values())
    if not ids:
        if set(index) - {"objectIdFieldName", "objectIds", "exceededTransferLimit"} or not empty_page(page, fields):
            raise ValueError("Unverified empty directory")
    elif (not isinstance(page["features"], list)
          or not fields.union({"OBJECTID"}).issubset({f["name"] for f in page["fields"]})
          or page.get("exceededTransferLimit", False) is not False):
        raise ValueError("Changed fields or incomplete page")
    rows, skipped, unidentified = [], [], []
    remaining = set(ids)
    claimed = set()
    for position, feature in enumerate(page["features"], 1):
        a = feature.get("attributes") if isinstance(feature, dict) else None
        oid = a.get("OBJECTID") if isinstance(a, dict) else None
        if type(oid) is not int:
            # A mistyped numeric ID can contradict the index even on a skipped row.
            if isinstance(oid, str):
                try:
                    oid = Decimal(oid)
                except InvalidOperation:
                    oid = None
                if oid is not None and not oid.is_finite():
                    raise ValueError("Invalid record ID")
            if isinstance(oid, (Decimal, float)):
                if oid in claimed:
                    raise ValueError("Duplicate record ID")
                claimed.add(oid)
            name = a.get(FIELDS["name"]) if isinstance(a, dict) else None
            unidentified.append(f"feature {position} {name or 'unnamed'}")
            continue
        if oid not in remaining:
            raise ValueError("Unexpected or duplicate record ID")
        remaining.remove(oid)
        row = {key: a[col].strip() if isinstance(a.get(col), str) else "" for key, col in FIELDS.items()}
        if (not all(row.values()) or row["state"] not in STATES
                or not re.fullmatch("[0-9]{4}", row["postcode"])
                or not row["hospital_type"].startswith(sector.upper() + " ")):
            skipped.append(f'#{oid} {row["name"] or "unnamed"}')
            continue
        rows.append(dict(record_id=oid, **row))
    if not claimed.issubset(remaining) or len(remaining) != len(unidentified) or (ids and not rows):
        raise ValueError("Incomplete or unreadable directory")
    # Only a single unmatched index ID can be attributed unambiguously.
    if len(remaining) == 1:
        unidentified[0] = f"#{remaining.pop()} {unidentified[0]}"
    skipped.extend(unidentified)
    licence = LICENCE
    if sector == "public":
        licence += ", based on Australian Institute of Health and Welfare material"
    meta = provenance(layer, OWNER, licence=licence, latest_data=stamp.strftime("%Y-%m"))
    meta.update(sector=sector, source_item=item_url, current_register=REGISTER, listed=len(ids),
                paging_complete=True, skipped_count=len(skipped), skipped=skipped,
                partial=bool(skipped), warning=WARNING)
    if months >= 3:
        meta["warning"] += " Map month at least three months old. Listings may be stale."
    return rows, meta


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("sector", choices=LAYERS, metavar="public|private")
    parser.add_argument("--state", choices=STATES, type=str.upper)
    parser.add_argument("--find", help="Text in hospital name or suburb")
    parser.add_argument("--postcode", help="Exact four-digit postcode")
    parser.add_argument("--json", action="store_true")
    layer = BASE
    try:
        args = parser.parse_args(argv)
        layer = BASE + LAYERS[args.sector][0] + "/FeatureServer/0"
        if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
            raise Invalid("Enter four digits for the postcode")
        # Preserve literal searches for punctuation in published labels.
        key = search_key if search_key(args.find or "") else literal_key
        term = key(args.find or "")
        if args.find is not None and not term:
            raise Invalid("Enter nonblank search text")
        rows, meta = directory(args.sector, layer, now or datetime.now(timezone.utc))
        matches = [r for r in rows if (not args.state or args.state == r["state"])
                   and (not args.postcode or args.postcode == r["postcode"])
                   and (term in key(r["name"]) or term in key(r["suburb"]))]
        meta.update(total=len(matches), returned=len(matches))
        if not rows:
            meta["warning"] += " No hospitals listed. Current declarations unknown."
        elif not matches:
            if meta["partial"]:
                return error_envelope(6, "No readable matches. Some listings could not be checked.", meta)
            return error_envelope(2, "No matching listing in this map. Current declaration unknown.", meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 6 if isinstance(exc, nzfetch.UnexpectedReply) else 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(layer, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Could not verify the hospital map. {exc}"
    return error_envelope(code, message, provenance(layer, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m.get("skipped", ""), m["source_url"], file=sys.stderr)
    else:
        print("{returned} of {listed} {sector} hospital listings | {latest_data} | retrieved {retrieved_at}".format(**m))
        print(m["warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in data["results"]:
            print("#{record_id} {name} | {hospital_type} | {street}, {suburb} {state} {postcode}".format(**r))
        print(m["licence"], m["source_url"])
        print("Current register", REGISTER)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
