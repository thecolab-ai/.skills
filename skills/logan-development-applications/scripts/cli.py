#!/usr/bin/env python3
"""Read a page of Logan City Council development application records."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://services5.arcgis.com/ZUCWDRj8F77Xo351/arcgis/rest/services"
PUBLISHER = "Logan City Council"
LICENCE = "CC BY 3.0 Australia"
LAYERS = {
    "decided": ("InitialDecision_Dat", "LatestDecision_Date", "Decision_Type"),
    "undecided": ("Decision_Status", "Decision_Due_Date"),
}
COMMON = ("Number", "Amendment", "Stage", "Lodgement_Date", "Status", "Description",
          "Development_Type_De", "Assessment_Category", "Property_Suburb", "Property_Address")
PROPERTY_DETAILS = ("Property_Lot_Plan", "Property_Zone", "Property_Division")
DATES = {"Lodgement_Date", "InitialDecision_Dat", "LatestDecision_Date", "Decision_Due_Date"}
FILTERS = {"suburb": "Property_Suburb", "number": "Number", "address": "Property_Address"}


def unaccent(text):
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unaccent(text)
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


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


def search_key(column, text):
    value = plain(text.replace(",", " ")).upper()
    if column == "Number":
        # PD Online links use dashes where the layer stores slashes.
        value = re.sub(r"\s*/\s*", "/", value)
        value = re.sub(r"^([A-Z]+) (\d+) (\d{4})$", r"\1/\2/\3", value)
    return value


def condition(column, value, original):
    field = f"UPPER(Application_{column})"
    address = column == "Property_Address"
    if address:
        # Both layers support bracket classes for street names and ranges.
        padded = re.sub(r"\bQLD\b", " QLD ", value).strip()
        patterns = {v.replace(" ", "[- ]") for v in (value, padded)}
    else:
        patterns = {value}
    # Keep literal matches when folding loses punctuation or repeated spaces.
    # Only the original allowlist may enter this alternative, never wildcards.
    literal = re.sub(r"[\u2010-\u2015\u2212]", "-", unaccent(original).strip().upper()).replace("’", "'")
    if literal != value and re.fullmatch(r"[A-Z0-9 './&-]{1,120}", literal):
        patterns.add(literal.replace("'", "''"))
    operator = "LIKE '%{}%'" if address else "= '{}'"
    return " OR ".join(f"{field} " + operator.format(v) for v in sorted(patterns))


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    cmd = parser.add_subparsers(required=True).add_parser("search", allow_abbrev=False,
                                                         help="query one council list")
    cmd.add_argument("list_name", choices=LAYERS)
    group = cmd.add_mutually_exclusive_group(required=True)
    for name in FILTERS:
        group.add_argument("--" + name, help="contains text" if name == "address" else "exact match")
    cmd.add_argument("--limit", type=int, default=20, help="rows per page (1 to 100)")
    cmd.add_argument("--offset", type=int, default=0, help="number of records to skip")
    cmd.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 100 or args.offset < 0:
        raise InputError("Use a limit of 1 to 100 and a non-negative offset")
    key = next(k for k in FILTERS if getattr(args, k) is not None)
    column = FILTERS[key]
    args.original = getattr(args, key)
    value = search_key(column, args.original)
    if not re.fullmatch(r"[A-Z0-9 ./&]{1,120}", value) or not re.search("[A-Z0-9]", value):
        raise InputError("Supply a name, street or application number without wildcards")
    return args, column, value


def request(url, **params):
    data = fetch_json(url + "?" + urlencode(dict(f="json", **params)), timeout=10,
                      max_bytes=2_000_000, allowed_hosts={"services5.arcgis.com"})
    if not isinstance(data, dict) or "next" in data or "nextRecord" in data:
        raise ValueError("Unexpected council response")
    if "error" in data:
        error = data["error"]
        code = error.get("code") if isinstance(error, dict) else None
        if code in (403, 429, 498, 499):
            raise nzfetch.Blocked(f"ArcGIS denied access ({code})")
        if isinstance(code, int) and code >= 500:
            raise nzfetch.FetchError(f"ArcGIS unavailable ({code})")
        raise ValueError(f"ArcGIS rejected the query ({code})")
    return data


def timestamp(value):
    if type(value) is not int:
        raise ValueError("Expected ArcGIS milliseconds")
    return datetime.fromtimestamp(value / 1000, timezone.utc)


def updated(layer, now):
    if layer["dateFieldsTimeReference"]["timeZone"] != "UTC":
        raise ValueError("Layer date reference changed")
    stamp = timestamp(layer["editingInfo"]["dataLastEditDate"])
    if now - stamp < timedelta(minutes=-5):
        raise ValueError(f"Nightly data is future dated ({stamp.isoformat()})")
    return stamp


def record(attrs, fields):
    if not isinstance(attrs, dict) or type(attrs["OBJECTID"]) is not int:
        raise ValueError("Missing council object ID")
    row = {"OBJECTID": attrs["OBJECTID"], "PDonline_Link": attrs["PDonline_Link"]}
    for name in fields:
        item = attrs["Application_" + name]
        if item is not None:
            if name in DATES:
                if type(item) is not int or item % 86400000:
                    raise ValueError("Expected a date at UTC midnight")
                item = timestamp(item).date().isoformat()
            elif name == "Stage":
                if type(item) is not int:
                    raise ValueError("Invalid stage number")
            elif not isinstance(item, str):
                raise ValueError("Unexpected value for " + name)
        row[name] = item
    for name in PROPERTY_DETAILS:
        item = attrs.get("Application_" + name)
        row[name] = item if isinstance(item, str) else None
    if not (row["Number"] or "").strip() or not row["Lodgement_Date"]:
        raise ValueError("Missing application number or lodgement date")
    return row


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
        return True  # A separate query verified the zero count.
    expected = {"objectIdFieldName": "OBJECTID", "globalIdFieldName": "GlobalID",
                "uniqueIdField": {"name": "OBJECTID", "isSystemMaintained": True}}
    return metadata == expected and metadata["uniqueIdField"]["isSystemMaintained"] is True


def search(url, args, column, value):
    now = datetime.now(timezone.utc)
    stamp = updated(request(url), now)
    where = condition(column, value, args.original)
    count = request(url + "/query", where=where, returnCountOnly="true")
    total = count["count"]
    if type(total) is not int or total < 0 or count.get("exceededTransferLimit", False) is not False:
        raise ValueError("Missing or invalid matching count")
    if args.offset and args.offset >= total:
        raise InputError(f"Offset outside {total} matching records")
    fields = COMMON + LAYERS[args.list_name]
    names = ["OBJECTID", "PDonline_Link"] + ["Application_" + f for f in fields]
    requested = names + ["Application_" + f for f in PROPERTY_DETAILS]
    page = request(url + "/query", where=where, outFields=",".join(requested), returnGeometry="false",
                   orderByFields="Application_Lodgement_Date DESC,OBJECTID ASC",
                   resultOffset=args.offset, resultRecordCount=args.limit)
    if not total and (set(count) - {"count", "exceededTransferLimit"} or not empty_page(page, names)):
        raise ValueError("Unverified empty council page")
    features = page["features"]
    if not isinstance(features, list) or len(features) != min(args.limit, total - args.offset):
        raise ValueError("Incomplete page or changed count. Repeat the search.")
    end = args.offset + len(features)
    if page.get("exceededTransferLimit", False) is not (end < total):
        raise ValueError("Transfer flag disagrees with council count")
    rows, skipped, seen = [], [], set()
    for pos, feature in enumerate(features, args.offset + 1):
        attrs = feature.get("attributes") if isinstance(feature, dict) else None
        if not isinstance(attrs, dict):
            attrs = {}
        oid = attrs.get("OBJECTID")
        label = f"row {pos}"
        if type(oid) is int:
            if oid in seen:
                raise ValueError("Duplicate record in page")
            seen.add(oid)
            label = f"#{oid}"
        actual = attrs.get("Application_" + column)
        if isinstance(actual, str) and actual.strip():
            key = search_key(column, actual)
            if not (value in key if column == "Property_Address" else value == key):
                raise ValueError("Council returned a row outside the requested filter")
        try:
            if not isinstance(actual, str) or not actual.strip():
                raise ValueError("Missing filter field")
            rows.append(record(attrs, fields))
        except (KeyError, ValueError, TypeError, OSError, OverflowError):
            skipped.append(f'{label} {attrs.get("Application_Number") or "unnamed"}')
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=stamp.isoformat(timespec="milliseconds").replace("+00:00", "Z"))
    if now - stamp > timedelta(days=3):
        meta["warning"] = "Council layer over three days old. Application status may have changed."
    if not total:
        meta["warning"] = "No matching applications listed. Status unknown. " + meta.get("warning", "")
    meta.update(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    if skipped:
        detail = f"Skipped {len(skipped)} records: " + ", ".join(skipped)
        meta["warning"] = (meta.get("warning", "") + " " + detail).strip()
        if not rows:
            return error_envelope(6, "No readable records on this page. " + detail, meta)
    meta.update(council_list=args.list_name, total=total, offset=args.offset, returned=len(rows),
                next_offset=end if end < total else None, paging_complete=end == total)
    return result_envelope(rows, meta)


def query(argv):
    url = ROOT + "/Logan_City_Undecided_Development_Applications/FeatureServer/0"
    try:
        args, column, value = arguments(argv)
        url = ROOT + f"/Logan_City_{args.list_name.title()}_Development_Applications/FeatureServer/0"
        return search(url, args, column, value)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, PUBLISHER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, PUBLISHER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify council records: {exc}", provenance(url, PUBLISHER))


def main(argv):
    data = query(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"{PUBLISHER} | {m['council_list']} | {m['returned']} of {m['total']} records "
              f"at offset {m['offset']} | next offset {m['next_offset'] if not m['paging_complete'] else 'none'}")
        if "warning" in m:
            print(m["warning"])
        for r in data["results"]:
            print(" | ".join(f"{k}: {v if v is not None else 'unknown'}" for k, v in r.items()))
        print(f"{m['source_url']} | data edited {m['latest_data']} | retrieved {m['retrieved_at']} | {LICENCE}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
