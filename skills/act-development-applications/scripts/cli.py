#!/usr/bin/env python3
"""Read a page of ACTmapi development application records."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://services1.arcgis.com/E5n4f1VY84i0xSjy/arcgis/rest/services"
PUBLISHER = "Australian Capital Territory"
LICENCE = ("CC BY 4.0. ACTmapi © Australian Capital Territory. Selected fields and formatted dates. "
           "Data terms and disclaimer: https://www.actmapi.act.gov.au/terms-and-conditions")
COMMON = ("OBJECTID", "DA_NUMBER", "DISTRICT", "DIVISION", "SECTION", "BLOCK",
          "LODGEMENT_DATE", "APPLICATION_TYPE", "SUBCLASS")
COMPLETED = ("DECISION_DATE", "DECISION", "ACTUAL_FINISH_DATE")
CODES = ("BLOCK_KEY", "ACTIVITY", "STATUS")
LAYERS = {"active": COMMON + ("BLOCK_KEY", "ACTIVITY"), "completed": COMMON + COMPLETED + CODES}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    cmd = parser.add_subparsers(required=True).add_parser("search", allow_abbrev=False,
                                                         help="query one ACTmapi list")
    cmd.add_argument("list_name", choices=LAYERS)
    group = cmd.add_mutually_exclusive_group(required=True)
    group.add_argument("--division", help="exact suburb or division name")
    group.add_argument("--da", help="DA number, optionally prefixed by DA")
    cmd.add_argument("--section", help="section within a division")
    cmd.add_argument("--block", help="block within a section")
    cmd.add_argument("--limit", type=int, default=50, help="rows per page (1 to 200)")
    cmd.add_argument("--offset", type=int, default=0, help="number of records to skip")
    cmd.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 200 or args.offset < 0:
        raise InputError("Use a limit of 1 to 200 and a non-negative offset")
    if args.section is not None and args.division is None:
        raise InputError("A section requires --division")
    if args.block is not None and args.section is None:
        raise InputError("A block requires --section")
    filters = {}
    if args.division is not None:
        name = plain(args.division).upper()
        # These are the two apostrophised names in ACTmapi's division list.
        name = {"OCONNOR": "O'CONNOR", "OMALLEY": "O'MALLEY"}.get(name, name)
        if not re.fullmatch("[A-Z][A-Z '-]{0,69}", name):
            raise InputError("Supply the division name without wildcards")
        filters["DIVISION"] = name
    for field, value in (("DA_NUMBER", args.da), ("SECTION", args.section), ("BLOCK", args.block)):
        if value is not None:
            if field == "DA_NUMBER":
                value = re.sub(r"^DA\s*[-‐‑‒–—―−]?\s*", "", value.strip(), flags=re.I)
            if not re.fullmatch("[0-9]{1,12}", value):
                raise InputError(f"Use digits for {field}")
            filters[field] = int(value)
    return args, filters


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


# ArcGIS omits fields and spatial metadata on these empty feature sets.
def verify_empty(data):
    if (data != {"objectIdFieldName": "OBJECTID", "globalIdFieldName": "",
                 "uniqueIdField": {"name": "OBJECTID", "isSystemMaintained": True}, "features": []}
            or data["uniqueIdField"]["isSystemMaintained"] is not True):
        raise ValueError("Unrecognised empty feature set")


def request(url, **params):
    data = fetch_json(url + "?" + urlencode(dict(f="json", **params)), timeout=10,
                      max_bytes=2_000_000, allowed_hosts={"services1.arcgis.com"})
    if not isinstance(data, dict):
        raise ValueError("Unexpected ACTmapi response")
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
        raise ValueError(f"Future layer edit ({stamp.isoformat()})")
    return stamp.isoformat(timespec="milliseconds").replace("+00:00", "Z"), now - stamp > timedelta(days=3)


def record(attrs, fields):
    if not isinstance(attrs, dict):
        raise ValueError("Missing attributes")
    row = {}
    for key in fields:
        value = attrs.get(key) if key in CODES else attrs[key]
        if value is None:
            if key in ("DA_NUMBER", "OBJECTID", "LODGEMENT_DATE"):
                raise ValueError(f"Missing {key}")
        elif key.endswith("_DATE"):
            if type(value) is not int or value % 86400000:
                raise ValueError("Expected date at UTC midnight")
            value = timestamp(value).date().isoformat()
        elif key in ("OBJECTID", "DA_NUMBER", "BLOCK", "SECTION", *CODES):
            if type(value) not in (int, float) or int(value) != value:
                raise ValueError(f"Unexpected {key}")
            value = int(value)
        elif not isinstance(value, str) or "\ufffd" in value:
            raise ValueError(f"Unexpected {key}")
        row[key] = value
    return row


def search(url, args, filters):
    stamp, stale = updated(request(url), datetime.now(timezone.utc))
    clauses = []
    for key, value in filters.items():
        literal = "'" + value.replace("'", "''") + "'" if isinstance(value, str) else str(value)
        clauses.append(f"{key} = {literal}")
    where = " AND ".join(clauses)
    count = request(url + "/query", where=where, returnCountOnly="true")
    total = count["count"]
    if type(total) is not int or total < 0 or count.get("exceededTransferLimit", False) is not False:
        raise ValueError("Missing or invalid matching count")
    if args.offset and args.offset >= total:
        raise InputError(f"Offset outside {total} matching records")
    fields = LAYERS[args.list_name]
    page = request(url + "/query", where=where, outFields=",".join(fields), returnGeometry="false",
                   orderByFields="LODGEMENT_DATE DESC,DA_NUMBER ASC,OBJECTID ASC",
                   resultOffset=args.offset, resultRecordCount=args.limit)
    if not total:
        if set(count) != {"count"}:
            raise ValueError("Unrecognised zero application count")
        verify_empty(page)
    features = page["features"]
    if not isinstance(features, list) or len(features) != min(args.limit, total - args.offset):
        raise ValueError("Incomplete page or changed count. Repeat the search.")
    end = args.offset + len(features)
    if page.get("exceededTransferLimit", False) is not (end < total):
        raise ValueError("Transfer flag disagrees with ACTmapi count")
    rows, order, skipped, seen = [], [], {}, set()
    for position, feature in enumerate(features, args.offset + 1):
        attrs = feature.get("attributes") if isinstance(feature, dict) else None
        oid = attrs.get("OBJECTID") if isinstance(attrs, dict) else None
        if type(oid) is not int or oid <= 0:
            skipped[f"row {position}"] = "Missing or invalid OBJECTID"
            continue
        if oid in seen:
            raise ValueError("Duplicate record in page")
        seen.add(oid)
        try:
            row = record(attrs, fields)
        except (ValueError, KeyError, TypeError, OverflowError, OSError) as exc:
            skipped[f"OBJECTID {oid}"] = str(exc)
            # A damaged description or decision can still leave evidence
            # that the server ignored the selection or page order.
            row = {}
            for key in {"LODGEMENT_DATE", "DA_NUMBER", *filters}:
                try:
                    row.update(record(attrs, (key,)))
                except (ValueError, KeyError, TypeError, OverflowError, OSError):
                    continue
        else:
            rows.append(row)
        if any(key in row and row[key] != value for key, value in filters.items()):
            raise ValueError("ACTmapi returned a different application or location")
        if "LODGEMENT_DATE" in row and "DA_NUMBER" in row:
            order.append((-attrs["LODGEMENT_DATE"], row["DA_NUMBER"], oid))
    if skipped and not rows:
        raise ValueError(f"No verifiable application records. Skipped {len(skipped)}: {', '.join(skipped)}")
    if order != sorted(order):
        raise ValueError("Application page out of order")
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=stamp)
    if stale:
        meta["warning"] = "Stale layer, over three days old. Application status may have changed."
    if not total:
        meta["warning"] = (meta.get("warning", "") + " No matching applications listed. Block status unknown.").strip()
    meta.update(layer=args.list_name, distinct_das_on_page=len({r["DA_NUMBER"] for r in rows}),
                total=total, offset=args.offset, returned=len(rows),
                skipped=list(skipped), skipped_count=len(skipped), skip_reasons=skipped, partial=bool(skipped),
                next_offset=end if end < total else None, paging_complete=end == total)
    return result_envelope(rows, meta)


def query(argv):
    url = ROOT + "/ACTGOV_ACTIVE_DEVELOPMENT_APPLICATIONS/FeatureServer/0"
    try:
        args, filters = arguments(argv)
        url = ROOT + f"/ACTGOV_{args.list_name.upper()}_DEVELOPMENT_APPLICATIONS/FeatureServer/0"
        return search(url, args, filters)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, PUBLISHER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, PUBLISHER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify ACTmapi records: {exc}", provenance(url, PUBLISHER))


def main(argv):
    data = query(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"{PUBLISHER} | {m['layer']} | {m['returned']} of {m['total']} records "
              f"at offset {m['offset']} | next offset {m['next_offset'] if not m['paging_complete'] else 'none'}")
        print(f"{m['distinct_das_on_page']} distinct DA numbers on this page. Rows can repeat a DA.")
        if m["skipped_count"]:
            print(f"Partial results, skipped {m['skipped_count']} records")
            for label, reason in m["skip_reasons"].items():
                print(f"  {label} | {reason}")
        for r in data["results"]:
            print(" | ".join(f"{k}: {v if v is not None else 'unknown'}" for k, v in r.items()))
        if m.get("warning"):
            print(m["warning"])
        print(f"{m['source_url']} | data edited {m['latest_data']} | retrieved {m['retrieved_at']} | {LICENCE}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
