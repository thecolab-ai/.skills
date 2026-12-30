#!/usr/bin/env python3
"""Read Brisbane City Council bicycle rack and repair station records."""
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
DATASETS = {"racks": "bicycle-racks", "repairs": "bike-repair-stations"}
PUBLISHER = "Brisbane City Council"
LICENCE = "© Brisbane City Council, CC BY 4.0"
AEST = timezone(timedelta(hours=10))
NOTE = ("Council inventory only. Capacity is bicycles, vacancies and equipment condition unknown. "
        "Map filters use council geometry. Where coordinate_conflict is true, the separate coordinate "
        "columns differ by over 0.0002 degrees on at least one axis. Exact position uncertain.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def place(text):
    """Expand common address tokens for comparison only."""
    value = re.sub(r"\bmt\.?(?= )", "mount", plain(text))
    value = re.sub(r"\b(?:st\.|saint)(?= )", "st", value)
    suffixes = {"rd": "road", "st": "street", "dr": "drive", "tce": "terrace",
                "ave": "avenue", "pde": "parade", "ln": "lane"}
    # Keep St in names like "510 St Pauls Terrace", even after a house number.
    street = r"st(?! (?:lucia|vincents|pauls|leonards)\b)"
    return re.sub(rf"(?<= )(rd|{street}|dr|tce|ave|pde|ln)\.?(?=$|[,/ ])",
                  lambda m: suffixes[m[1]], value)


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


def facility(row, kind):
    item = {}
    ident = row["objectid"]
    if type(ident) is not int or ident <= 0:
        raise ValueError("Invalid object ID")
    item["objectid"] = ident
    fields = ["location", "suburb"]
    if kind == "racks":
        fields.extend(["address", "rack_type"])
        capacity = row["capacity"]
        if capacity is not None and (type(capacity) is not int or capacity < 0):
            raise ValueError("Invalid capacity")
        item["capacity"] = capacity
    for key in fields:
        value = row[key]
        if key in ("rack_type", "address") and (value is None or value == ""):
            item[key] = None
        elif isinstance(value, str) and value.strip() and "\ufffd" not in value:
            item[key] = value.strip()
        else:
            raise ValueError(f"Missing or invalid {key}")
    lon, lat = row["geo_point_2d"]["lon"], row["geo_point_2d"]["lat"]
    col_lon, col_lat = row["longitude"], row["latitude"]
    geom = row["geo_shape"]["geometry"]
    if (geom["type"] != "Point" or geom["coordinates"] != [lon, lat]
            or not (152 < lon < 154 and -28.5 < lat < -26.5)
            or not (152 < col_lon < 154 and -28.5 < col_lat < -26.5)):
        raise ValueError("Invalid Brisbane point")
    return dict(item, longitude=lon, latitude=lat, column_longitude=col_lon, column_latitude=col_lat,
                coordinate_conflict=max(abs(col_lon - lon), abs(col_lat - lat)) > 0.0002)


def suburb_key(text):
    # Alternate suburb labels in the council rack export. Keep the published spelling in results.
    name = place(text)
    return {"grennslopes": "greenslopes", "upper mount gravat": "upper mount gravatt",
            "michelton": "mitchelton", "tenneriffe": "teneriffe", "stone corner": "stones corner",
            "yeerongapilly": "yeerongpilly", "doonlandella": "doolandella"}.get(name, name)


def select(rows, count, args):
    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError("Incomplete facility export")
    ids = Counter(r["objectid"] for r in rows if isinstance(r, dict) and type(r.get("objectid")) is int)
    matches, skipped = [], []
    fragment, location, suburb = plain(args.location), place(args.location), suburb_key(args.suburb)
    for pos, row in enumerate(rows, 1):
        try:
            item = facility(row, args.kind)
            if ids[item["objectid"]] != 1:
                raise ValueError("Duplicate object ID")
        except (KeyError, ValueError, TypeError) as exc:
            ident = row.get("objectid") if isinstance(row, dict) else None
            skipped.append(dict(row=pos, objectid=ident if type(ident) is int else None, reason=str(exc)))
            continue
        if location and not any(fragment in plain(item.get(k)) or location in place(item.get(k))
                                for k in ("address", "location")):
            continue
        if suburb and suburb != suburb_key(item["suburb"]):
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= item["longitude"] <= east and south <= item["latitude"] <= north):
                continue
        matches.append(item)
    if rows and not matches:
        if skipped:
            raise ValueError("No verifiable matches in incomplete facility data")
        raise Invalid("No matching facilities in this council dataset")
    return sorted(matches, key=lambda x: (x["suburb"], x["location"], x["objectid"])), skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=DATASETS)
    parser.add_argument("--location", help="Text in the address or location")
    parser.add_argument("--suburb", help="Exact suburb name")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    url = BASE
    try:
        args = parser.parse_args(argv)
        dataset = DATASETS[args.kind]
        url += dataset
        if any(s is not None and not plain(s) for s in (args.location, args.suburb)):
            raise Invalid("Supply non-blank filters or omit them")
        data = fetch(url)
        info, custom = data["metas"]["default"], data["metas"]["custom"]
        count = info["records_count"]
        attributions = info["attributions"]
        if (data["dataset_id"] != dataset or info["publisher"] != PUBLISHER or type(count) is not int
                or info["license"] != "CC BY 4.0"
                or not isinstance(attributions, list) or not attributions
                or any(not isinstance(a, str) or not a.strip() for a in attributions)
                or not any(PUBLISHER in a for a in attributions)):
            raise ValueError("Unexpected dataset, attribution or record count")
        licence = ", ".join([*(a.strip() for a in attributions), info["license"]])
        updated = date.fromisoformat(custom["last-updated-custom"])
        due = date.fromisoformat(custom["update-due-custom"])
        snapshot = date.fromisoformat(custom["data-temporal-coverage-to-custom"])
        today = datetime.now(AEST).date()
        if not snapshot <= updated <= today or due < updated:
            raise ValueError("Inconsistent council dates")
        note = NOTE
        if today > due or (today - snapshot).days > (220 if args.kind == "racks" else 760):
            note += " Inventory may be stale."
        export = url + "/exports/json?limit=-1"
        matches, skipped = select(fetch(export), count, args)
        meta = provenance(url, PUBLISHER, licence=licence, latest_data=snapshot.isoformat())
        meta.update(updated=updated.isoformat(), export_url=export, update_due=due.isoformat(), kind=args.kind, total=count,
                    returned=len(matches), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, warning=note)
        if not count:
            meta["warning"] += " No facilities listed. Current conditions unknown."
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
        code, message = 6, f"Cannot verify bicycle facilities: {exc}"
    return error_envelope(code, message, provenance(url, PUBLISHER, licence=LICENCE))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if any(a in ("--json", "--format") or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["licence"], m["source_url"])
        print("Snapshot", m["latest_data"], "updated", m["updated"], "AEST. Retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], m["kind"], m["warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], "records")
        for gap in m["skipped"]:
            print("Row", gap["row"], gap["objectid"], gap["reason"])
        for s in data["results"]:
            print(s["objectid"], s["suburb"], s["location"], sep=" | ")
            if m["kind"] == "racks":
                print(s["address"] or "address unknown", s["rack_type"] or "type unknown",
                      "capacity", s["capacity"] if s["capacity"] is not None else "unknown")
            print("Map latitude", s["latitude"], "longitude", s["longitude"])
            if s["coordinate_conflict"]:
                print("coordinate_conflict true. Column latitude", s["column_latitude"], "longitude", s["column_longitude"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
