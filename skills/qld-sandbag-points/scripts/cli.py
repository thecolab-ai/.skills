#!/usr/bin/env python3
"""Read listed sandbag filling points on Queensland council dashboards."""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch

FEEDS = {
    "douglas": "https://dashboard.douglas.qld.gov.au/dashboard/imsEvac",
    "fraser-coast": "https://disaster.frasercoast.qld.gov.au/dashboard/imsEvac",
}
COUNCILS = {"douglas": "Douglas Shire Council", "fraser-coast": "Fraser Coast Regional Council"}
PUBLISHER = "QIT Plus via Queensland council disaster dashboards"
LICENCE = "Copyright 2018 QIT Plus IMS:V1"
NOTICE = ("Sandbag filling point directory only. Coverage may be incomplete. Individual listings can be months "
          "old. Dashboard labels do not establish current opening, stock or access. No evacuation information.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def label(value, optional=False):
    if not isinstance(value, str) or "\ufffd" in value or "<" in value or (not optional and not value.strip()):
        raise ValueError("Missing or malformed listing text")
    return value.strip() or None


def parse(data, now, council):
    if (data["type"] != "FeatureCollection" or set(data) != {"type", "features", "published", "rights"}
            or not isinstance(data["features"], list) or data["rights"]["ownership"] != "QIT Plus"
            or data["rights"]["copyright"] != LICENCE):
        raise ValueError("Unexpected dashboard feed or rights")
    # .NET timestamps can carry seven fractional digits. Parse to microseconds
    # for age checks on Python 3.10, retaining the original UTC text in output.
    raw = data["published"]
    if not isinstance(raw, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,7})?Z", raw):
        raise ValueError("Missing or changed UTC publication time")
    base, _, fraction = raw[:-1].partition(".")
    stamp = datetime.fromisoformat(base + "." + fraction[:6].ljust(6, "0") + "+00:00")
    if stamp > now + timedelta(minutes=5):
        raise ValueError("Directory timestamp is future dated")
    rows = []
    for feature in data["features"]:
        props = feature["properties"]
        kind = label(props["buildingtype"])
        if kind != "Sandbag Filling Point":
            if "sand" in kind.casefold():
                raise ValueError("Unrecognised sandbag listing type")
            continue
        if (feature["type"] != "Feature" or type(feature["id"]) is not int
                or props["organisation"] != COUNCILS[council]):
            raise ValueError("Unrecognised council or listing")
        point = feature["geometry"]
        if point["type"] != "Point" or not isinstance(point["coordinates"], list):
            raise ValueError("Missing sandbag point geometry")
        lon, lat = point["coordinates"]
        if (type(lon) not in (int, float) or type(lat) not in (int, float)
                or not (137 <= lon <= 155 and -30 <= lat <= -9)):
            raise ValueError("Invalid Queensland point")
        match = re.fullmatch(r"/Date\(([0-9]{13})\)/", feature["temporal"]["lastupdated"])
        if not match:
            raise ValueError("Missing listing date")
        updated = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=int(match[1]))
        if updated > stamp + timedelta(minutes=5):
            raise ValueError("Future listing date")
        rows.append(dict(id=feature["id"], name=label(props["buildingname"]), address=label(props["buildingaddress"]),
                         dashboard_label=label(props["status"]), council_note=label(props.get("note") or "", optional=True),
                         record_updated=updated.isoformat().replace("+00:00", "Z"),
                         over_24h_old=now - updated > timedelta(days=1), longitude=lon, latitude=lat))
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("No verifiable sandbag filling points or duplicate IDs. Coverage unknown.")
    return raw, rows, now - stamp


def lookup(args, url):
    if args.place is not None and not plain(args.place):
        raise InputError("Supply part of the site label")
    host = url.split("/")[2]
    data = nzfetch.fetch_json(url, allowed_hosts={host}, timeout=15, max_bytes=750000)
    try:
        update, rows, age = parse(data, datetime.now(timezone.utc), args.council)
    except (TypeError, KeyError) as exc:
        raise ValueError("Missing or changed dashboard fields") from exc
    selected = []
    for row in rows:
        if args.place and plain(args.place) not in plain(row["name"] + " " + row["address"]):
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
                continue
        selected.append(row)
    if not selected:
        raise InputError("No matching sandbag filling point listing. Coverage unknown.")
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=update)
    meta.update(total=len(rows), returned=len(selected), paging_complete=True, partial=True,
                council=COUNCILS[args.council], viewer_url=url.split("/dashboard/")[0] + "/",
                excluded_other_types=len(data["features"]) - len(rows),
                warning=NOTICE, date_basis="Directory published and individual listing updates in UTC", coordinate_system="WGS84 decimal degrees")
    if age > timedelta(hours=1):
        meta["warning"] += " Stale directory. Published over an hour ago."
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r, "geometry": {
            "type": "Point", "coordinates": [r["longitude"], r["latitude"]]}} for r in selected], meta)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=FEEDS)
    parser.add_argument("--place", help="part of name or address")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv)
    url = FEEDS["douglas"]
    try:
        args = parser.parse_args(argv)
        url = FEEDS[args.council]
        payload = lookup(args, url)
    except (nzfetch.FetchError, ValueError, OverflowError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Check sandbag directory: "}.get(code, "")
        payload = error_envelope(code, prefix + str(exc), provenance(url, PUBLISHER, licence=LICENCE),
                                 retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{meta['council']} | {meta['returned']} of {meta['total']} sandbag filling point locations")
        print(f"Directory published {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(meta["warning"], LICENCE, url, meta["viewer_url"], sep="\n")
        for r in payload["results"]:
            print(r["name"], r["address"], f"WGS84 lon {r['longitude']} lat {r['latitude']}", sep=" | ")
            age = " (over 24h old)" if r["over_24h_old"] else ""
            print(f"Dashboard label {r['dashboard_label']} | record updated {r['record_updated']}{age}")
            if r["council_note"]:
                print("Council note", r["council_note"], sep=" | ")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
