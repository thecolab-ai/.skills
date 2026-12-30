#!/usr/bin/env python3
"""List City of Gold Coast dog area sections, restrictions and facilities."""
import html
import re
import unicodedata
import argparse
from collections import Counter
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "services-ap1.arcgis.com"
URL = ("https://services-ap1.arcgis.com/lnVW0dLI3fvST2hd/arcgis/rest/services/"
       "Dog_Areas/FeatureServer/0")
OWNER = "City of Gold Coast"
MAP = "https://www.goldcoast.qld.gov.au/Services/Animals-pets/Dog-exercise-areas/Dog-exercise-area-map"
NOTICE = ("Records cover sections only. City guidance checked 2026-12-23 includes no dogs in playgrounds, swimming enclosures, "
          "food preparation areas or within 200 m of flagged bathing areas. Off leash only in signed "
          "zones at allowed times. Facility labels do not establish permission. See map and signs. "
          "Null fields and current conditions unknown.")
FIELDS = ("OBJECTID", "DOG_AREA_TYPE", "DOG_AREA_NAME", "SUBURB", "COMMENTS", "MAP_NUMBER",
          "TIME_RESTRICTIONS", "SWIMMING_ACCESS", "FULLY_FENCED")
TYPES = {"DOG EXERCISE AREAS", "NO DOGS ALLOWED", "PLAYGROUND IN DOLA"}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def search_key(text):
    return re.sub(r"[\W_]+", " ", plain(text)).strip()


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--suburb", help="whole suburb name")
    p.add_argument("--name", help="part of a park or area name")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if not (args.suburb or args.name):
        p.error("provide a suburb or area name")
    for key in ("suburb", "name"):
        value = getattr(args, key)
        if value is not None:
            if not search_key(value):
                p.error(f"empty {key} filter")
            setattr(args, key, search_key(value))
    return args


def record(feature):
    attrs = feature["attributes"]
    item = {}
    for key in FIELDS:
        value = attrs[key]
        if key == "OBJECTID":
            if type(value) is not int or value < 1:
                raise ValueError("invalid feature ID")
        elif key == "MAP_NUMBER":
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError("invalid map number")
        elif key in ("SWIMMING_ACCESS", "FULLY_FENCED"):
            if value not in (None, "NO", "YES"):
                raise ValueError(f"unrecognised {key}")
        elif key in ("COMMENTS", "TIME_RESTRICTIONS") and value is None:
            pass
        elif not isinstance(value, str) or not value.strip() or "\ufffd" in value:
            raise ValueError(f"invalid {key}")
        item[key.lower()] = value.strip() if isinstance(value, str) else value
    if item["dog_area_type"] not in TYPES:
        raise ValueError("unknown area type")
    return item


def arcgis_json(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=True, accept="application/json,*/*", **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or unquote(actual.path).rstrip("/") != unquote(expected.path).rstrip("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested dataset or query")
    return json.loads(body)


def fetch(path="", **params):
    url = URL + path + "?" + urlencode(dict(f="json", **params))
    data = arcgis_json(url, timeout=15, allowed_hosts=[HOST], max_bytes=1000000)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if code in (401, 403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if type(code) is int and 500 <= code < 600:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
    if not isinstance(data, dict) or "error" in data or data.get("exceededTransferLimit", False) is not False:
        raise ValueError("ArcGIS error or truncated response")
    return data


def lookup(args):
    ms = fetch()["editingInfo"]["dataLastEditDate"]
    if type(ms) is not int:
        raise ValueError("invalid data edit time")
    stamp = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)
    age = datetime.now(timezone.utc) - stamp
    if age < timedelta(0):
        raise ValueError("future layer edit date")
    summary = fetch("/query", where="1=1", returnCountOnly="true")
    count = summary["count"]
    if type(count) is not int or not 0 <= count <= 2000:
        raise ValueError("invalid or oversized inventory")
    page = fetch("/query", where="1=1", outFields=",".join(FIELDS), returnGeometry="false")
    rows = page["features"]
    if count == 0:
        # The empty ArcGIS reply still identifies the layer's ID fields.
        if (set(summary) != {"count"} or set(page) != {"objectIdFieldName", "uniqueIdField", "globalIdFieldName", "features"}
                or page["objectIdFieldName"] != "OBJECTID" or page["globalIdFieldName"] != "GLOBALID"
                or page["uniqueIdField"] != {"name": "OBJECTID", "isSystemMaintained": True}):
            raise ValueError("Unverified empty area inventory")
    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError("incomplete area inventory")
    attributes = [r["attributes"] if isinstance(r, dict) and isinstance(r.get("attributes"), dict)
                  else {} for r in rows]
    ids = Counter(a["OBJECTID"] for a in attributes if type(a.get("OBJECTID")) is int)
    areas, skipped = [], []
    for pos, attrs in enumerate(attributes, 1):
        try:
            area = record({"attributes": attrs})
            if ids[area["objectid"]] > 1:
                raise ValueError("duplicate feature ID")
        except (ValueError, KeyError) as exc:
            skipped.append(f"row {pos} {attrs.get('DOG_AREA_NAME') or 'unnamed'} "
                           f"(feature {attrs.get('OBJECTID', 'unknown')}, {exc})")
            continue
        areas.append(area)
    if areas and not skipped and {r["dog_area_type"] for r in areas} != TYPES:
        raise ValueError("missing area sections")
    matches = [r for r in areas if (not args.suburb or args.suburb == search_key(r["suburb"]))
               and (not args.name or args.name in search_key(r["dog_area_name"]))]
    if skipped:
        detail = f"Skipped {len(skipped)} sections: " + ", ".join(skipped)
        if not matches:
            raise ValueError("Cannot verify matches in partial inventory. " + detail)
    if areas and not matches:
        raise InvalidInput("no listed sections match, check spelling or broaden filters")
    matches.sort(key=lambda r: (r["suburb"], r["dog_area_name"], r["dog_area_type"], r["objectid"]))
    meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=stamp.isoformat())
    meta.update(total_count=len(matches), inventory_count=count, paging_finished=True,
                warning=("Layer is over 60 days old. " if age > timedelta(days=60) else "") + NOTICE, map_and_rules=MAP, timezone="Australia/Brisbane")
    if not areas:
        meta["warning"] += " No dog areas listed. Local rules unknown."
    if skipped:
        meta.update(partial=True, skipped_count=len(skipped))
        meta["warning"] += " " + detail
    return matches, meta


def display(rows, meta):
    print(f"{OWNER} | {URL}\nRetrieved {meta['retrieved_at']} | layer edited {meta['latest_data']}")
    label = "Verified" if meta.get("partial") else "All"
    print(f"{MAP}\n{meta['warning']}\n{label} {len(rows)} matching sections | times AEST (UTC+10)")
    for r in rows:
        print(f"{r['dog_area_name']} | {r['suburb']} | {r['dog_area_type']} | feature {r['objectid']}")
        print(f"  Time field: {r['time_restrictions'] or 'unknown'} | comments: {r['comments'] or 'unknown'}")
        print(f"  Fully fenced: {r['fully_fenced'] or 'unknown'} | swimming label: {r['swimming_access'] or 'unknown'}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv
    try:
        args = arguments(argv)
        rows, meta = lookup(args)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid inventory: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    if machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
