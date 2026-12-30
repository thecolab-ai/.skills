#!/usr/bin/env python3
"""Read Brisbane City Council passenger and commercial loading sign records."""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import re
import unicodedata
import nzfetch
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

BASE = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/"
DATASETS = {"passenger": "two-minute-passenger-loading-zones", "commercial": "commercial-vehicle-loading-zones"}
PUBLISHER = "Brisbane City Council"
LICENCE = "© Brisbane City Council 2025, CC BY 4.0"
AEST = timezone(timedelta(hours=10))
NOTE = ("Indicative sign records only. Mixed signs appear in both datasets. No bay counts, vacancies "
        "or permission to park. Check local signs. Times as printed in Brisbane (AEST, UTC+10). "
        "Blank or incomplete times are unknown.")
FIELDS = {
    "asset_id": "assetid", "street": "street", "suburb": "suburb", "direction": "signdirection",
    "sign_status": "assetlifecycle", "restriction": "parking_restriction_type",
    "days_and_times": "parkingrestrictiondaysandtimes", "additional_text": "parkingrestrictiondescription",
}
STREET_TYPES = {
    "st": "street", "rd": "road", "tce": "terrace", "ave": "avenue", "pde": "parade",
    "ln": "lane", "dr": "drive", "pl": "place", "cres": "crescent", "blvd": "boulevard",
    "cl": "close", "esp": "esplanade",
}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def checked_bytes(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != requested.hostname
            or actual.port not in (None, 443) or actual.username is not None):
        raise ValueError("Unexpected response origin")
    if (actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True))
            != sorted(parse_qsl(requested.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the source path or query")
    return body


def fetch_json(url, **options):
    body = checked_bytes(url, accept="application/json,*/*", expect_json=True, **options)
    data = json.loads(body.decode("utf-8"))
    if isinstance(data, dict):
        links = data.get("links")
        more = (isinstance(links, dict) and links.get("next")) or (
            isinstance(links, list) and any(isinstance(link, dict) and link.get("rel") == "next" for link in links)
        )
        if ("error" in data or data.get("errors") or data.get("next") or more
                or data.get("data_visible", True) is not True or data.get("success") is False):
            raise ValueError("Council returned an error, hidden data or an incomplete page")
    return data


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    return fetch_json(url, allowed_hosts={"data.brisbane.qld.gov.au"}, timeout=18, max_bytes=5000000)


def street_key(value):
    name, space, suffix = plain(value).rpartition(" ")
    if name:
        suffix = STREET_TYPES.get(suffix.rstrip("."), suffix)
    return name + space + suffix


def sign(row, kind):
    item = {}
    for key, column in FIELDS.items():
        value = row[column]
        if key in ("additional_text", "days_and_times") and (value is None or value == ""):
            item[key] = None
        elif isinstance(value, str) and value.strip() and "\ufffd" not in value:
            item[key] = value.strip()
        else:
            raise ValueError(f"Missing or invalid {column}")
    if (row["signcategory"] != "Loading Zones" or item["restriction"] != row["parkingrestrictiontype"]
            or kind not in item["restriction"].casefold()):
        raise ValueError("Inconsistent restriction labels")
    item["mixed"] = all(use in item["restriction"].casefold() for use in DATASETS)
    for column in ("parkingrestrictioncode", "bccallocationcode"):
        value = row.get(column)
        if value is not None and not isinstance(value, str):
            raise ValueError(f"Invalid {column}")
        item[column] = value
    for key in ("signtemporary", "relatedsigns", "multisignsegment"):
        if type(row[key]) is not int or row[key] not in (0, 1):
            raise ValueError(f"Invalid {key}")
        item[key] = row[key]
    lon, lat = row["longitude"], row["latitude"]
    point = row["geo_point_2d"]
    if not (152 < lon < 154 and -28.5 < lat < -26.5
            and abs(point["lon"] - lon) <= 0.000001
            and abs(point["lat"] - lat) <= 0.000001):
        raise ValueError("Invalid or conflicting Brisbane coordinates")
    return dict(item, longitude=lon, latitude=lat)


def select(rows, count, args):
    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError("Incomplete sign export")
    ids = Counter(r["assetid"].strip() for r in rows if isinstance(r, dict) and isinstance(r.get("assetid"), str))
    matches, skipped = [], []
    for pos, row in enumerate(rows, 1):
        try:
            item = sign(row, args.kind)
            if ids[item["asset_id"]] != 1:
                raise ValueError("Repeated sign asset")
        except (KeyError, ValueError, TypeError, OverflowError) as exc:
            ident = row.get("assetid") if isinstance(row, dict) else None
            skipped.append(dict(row=pos, asset_id=ident if isinstance(ident, str) else None, reason=str(exc)))
            continue
        if args.asset_id and plain(args.asset_id) != plain(item["asset_id"]):
            continue
        if args.mixed and not item["mixed"]:
            continue
        # A partial name like "Little St" can also mean "Little Stanley Street".
        if (args.street and plain(args.street) not in plain(item["street"])
                and street_key(args.street) not in street_key(item["street"])):
            continue
        if args.exact_street and street_key(args.exact_street) != street_key(item["street"]):
            continue
        if args.suburb and plain(args.suburb) != plain(item["suburb"]):
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= item["longitude"] <= east and south <= item["latitude"] <= north):
                continue
        matches.append(item)
    if rows and not matches and not skipped:
        raise Invalid("No matching signs in this council dataset")
    return sorted(matches, key=lambda x: (x["suburb"], x["street"], x["asset_id"])), skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=DATASETS)
    street = parser.add_mutually_exclusive_group()
    street.add_argument("--street", help="Part of the street name")
    street.add_argument("--exact-street", help="Full street name including type, e.g. Wickham Tce")
    parser.add_argument("--suburb", help="Exact suburb name")
    parser.add_argument("--asset-id", help="Exact sign asset ID")
    parser.add_argument("--mixed", action="store_true", help="Only signs listing both passenger and commercial loading")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    url = BASE
    try:
        args = parser.parse_args(argv)
        dataset = DATASETS[args.kind]
        url += dataset
        if any(s is not None and not plain(s) for s in (args.street, args.exact_street, args.suburb, args.asset_id)):
            raise Invalid("Supply non-blank filters or omit them")
        data = fetch(url)
        info, custom = data["metas"]["default"], data["metas"]["custom"]
        count = info["records_count"]
        if (data["dataset_id"] != dataset or info["publisher"] != PUBLISHER or type(count) is not int
                or info["license"] != "CC BY 4.0" or info["attributions"] != ["© Brisbane City Council 2025"]):
            raise ValueError("Unexpected dataset, attribution or record count")
        updated = date.fromisoformat(custom["last-updated-custom"])
        due = date.fromisoformat(custom["update-due-custom"])
        today = datetime.now(AEST).date()
        if updated > today or due < updated:
            raise ValueError(f"Stale or unexpected monthly snapshot (updated {updated}, due {due})")
        export = url + "/exports/json?limit=-1"
        matches, skipped = select(fetch(export), count, args)
        meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=updated.isoformat())
        meta.update(export_url=export, update_due=due.isoformat(), kind=args.kind, total=count,
                    returned=len(matches), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, warning=NOTE)
        if skipped and not matches:
            ids = ", ".join(g["asset_id"] or f"row {g['row']}" for g in skipped)
            return error_envelope(6, f"No verifiable matches. Skipped {len(skipped)} signs ({ids})", meta)
        if not count:
            meta["warning"] += " No signs listed. Current conditions unknown."
        if today > due or (due - updated).days > 45:
            meta["warning"] += " Stale council snapshot. Current restrictions unknown."
        if args.format == "geojson":
            return geojson_envelope([dict(type="Feature", properties=s, geometry=dict(
                type="Point", coordinates=[s["longitude"], s["latitude"]])) for s in matches], meta)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, PUBLISHER, licence=LICENCE), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        code, message = 6, f"Cannot verify loading signs: {exc}"
    return error_envelope(code, message, provenance(url, PUBLISHER, licence=LICENCE))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if any(a in ("--json", "--format") or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(LICENCE, m["source_url"])
        print("Updated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "signs.", m["warning"])
        if m["partial"]:
            print("Partial. Skipped signs", m["skipped_count"])
            for gap in m["skipped"]:
                print("Row", gap["row"], gap["asset_id"], gap["reason"])
        for s in data["results"]:
            print(s["street"], s["suburb"], s["asset_id"], s["sign_status"], s["direction"], sep=" | ")
            print(s["restriction"], s["days_and_times"] or "times unknown", s["additional_text"] or "additional text unknown", sep=" | ")
            print("Restriction code", s["parkingrestrictioncode"] or "unknown",
                  "| BCC sign code", s["bccallocationcode"] or "unknown")
            print("Latitude", s["latitude"], "longitude", s["longitude"], "temporary flag", s["signtemporary"],
                  "related signs", s["relatedsigns"], "multi-sign segment", s["multisignsegment"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
