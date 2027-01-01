#!/usr/bin/env python3
"""Read historical earthquakes by New Zealand calendar date from GeoNet WFS."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ, NewZealandTime  # noqa: E402

URL = "https://wfs.geonet.org.nz/geonet/ows"
LIMIT = 500
NOTICE = ("GeoNet catalogue entries can be revised. Only entries labelled earthquake are returned. "
          "Other events, including unclassified entries, are excluded. This is not a warning feed.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def midnight(text):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        raise Invalid("Use YYYY-MM-DD")
    try:
        return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=NZ)
    except ValueError as exc:
        raise Invalid("Invalid calendar date") from exc


def utc(when):
    return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def request(args):
    start = midnight(args.start)
    last = midnight(args.end or args.start)
    if start.year < 1800 or last.date() >= datetime.now(NZ).date():
        raise Invalid("Use completed NZ days from 1800 onwards")
    if not 0 <= (last - start).days < 31:
        raise Invalid("Select 1 to 31 consecutive days")
    if start.year < 1991 and isinstance(NZ, NewZealandTime):
        raise Invalid("Historical dates before 1991 require Pacific/Auckland time zone data")
    end = last + timedelta(days=1)
    filters = [f"origintime>='{utc(start)}'", f"origintime<'{utc(end)}'"]
    if args.min_mag is not None:
        if not math.isfinite(args.min_mag) or not -9 < args.min_mag <= 10:
            raise Invalid("Use a finite minimum magnitude above -9 and at most 10")
        filters.append(f"magnitude>={args.min_mag}")
    if args.bbox:
        filters.append("BBOX(origin_geom," + ",".join(map(str, args.bbox)) + ")")
    query = urlencode(dict(service="WFS", version="1.0.0", request="GetFeature",
                           typeName="geonet:quake_search_v1", outputFormat="json",
                           maxFeatures=LIMIT + 1, cql_filter=" AND ".join(filters)))
    return URL + "?" + query, start, end


def catalogue(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"wfs.geonet.org.nz"}, timeout=12,
                                        max_bytes=2_000_000, accept="application/json,*/*", expect_json=True)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.netloc.lower() != expected.netloc
            or actual.path.removesuffix("/") != expected.path
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) != sorted(parse_qsl(expected.query))):
        raise ValueError("Redirect changed the GeoNet search")
    # A second features key could otherwise mask an earlier list of events.
    def unique_fields(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError("Duplicate GeoNet field")
        return fields

    return json.loads(body.decode("utf-8"), object_pairs_hook=unique_fields)


def measurement(value):
    if value is None or value == -9:
        return None
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Invalid measurement")
    return value


def identity(props, start, end):
    public_id = props.get("publicid")
    if not isinstance(public_id, str) or not public_id.strip():
        raise ValueError("Missing public ID")
    stamp = props.get("origintime")
    if not isinstance(stamp, str) or not stamp.endswith("Z"):
        raise ValueError("Missing UTC origin time")
    origin = datetime.fromisoformat(stamp[:-1] + "+00:00")
    if not start <= origin < end:
        raise ValueError("Origin outside requested dates")
    return public_id, stamp, origin


def event(feature, props, start, end, args):
    public_id, stamp, origin = identity(props, start, end)
    geom = feature.get("geometry")
    if not isinstance(geom, dict) or geom.get("type") != "Point":
        raise ValueError("Missing epicentre")
    lon, lat = geom.get("coordinates") or []
    if not all(type(v) in (float, int) for v in (lon, lat)) or not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError("Invalid epicentre")
    if args.bbox:
        west, south, east, north = args.bbox
        if not west <= lon <= east or not south <= lat <= north:
            raise ValueError("Outside requested box")
    mag = measurement(props["magnitude"])
    if args.min_mag is not None and (mag is None or mag < args.min_mag):
        raise ValueError("Below requested magnitude")
    return dict(public_id=public_id, origin_utc=stamp, origin_nz=origin.astimezone(NZ).isoformat(),
                longitude=lon, latitude=lat, magnitude=mag, magnitude_type=props.get("magnitudetype") or None,
                depth_km=measurement(props["depth"]), depth_type=props.get("depthtype") or None,
                evaluation_status=props.get("evaluationstatus") or None,
                evaluation_mode=props.get("evaluationmode") or None, modified_utc=props.get("modificationtime"))


def parse(data, start, end, args):
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection" or not isinstance(data.get("features"), list):
        raise ValueError("Expected GeoNet FeatureCollection")
    features = data["features"]
    counts = {"numberMatched", "totalFeatures", "numberReturned"}
    if (len(features) > LIMIT or data.get("next") or data.get("links")
            or any(type(data[k]) is not int or data[k] != len(features) for k in counts & data.keys())
            or {"error", "errors", "exception"} & data.keys()):
        raise ValueError("Incomplete or oversized result. Narrow the date range, magnitude or bounding box")
    rows, skipped, excluded = [], [], {}
    for number, feature in enumerate(features, 1):
        props = feature.get("properties") if isinstance(feature, dict) else None
        try:
            if not isinstance(props, dict) or feature.get("type") != "Feature":
                raise ValueError("Malformed feature")
            kind = props["eventtype"]
            if not isinstance(kind, str) or (kind != "earthquake" and kind.strip().casefold() == "earthquake"):
                raise ValueError("Invalid event type")
            if props.get("evaluationstatus") in ("rejected", "deleted"):
                kind = props["evaluationstatus"]
            if kind != "earthquake":
                # Excluded events may be unlocatable. Still verify the event and day.
                identity(props, start, end)
                excluded[kind or "unclassified"] = excluded.get(kind or "unclassified", 0) + 1
                continue
            rows.append(event(feature, props, start, end, args))
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            skipped.append(dict(row=number, public_id=props.get("publicid") if isinstance(props, dict) else None,
                                reason=str(exc)))
    if not rows and data.keys() - counts - {"type", "features"}:
        raise ValueError("Unrecognised empty GeoNet collection")
    if skipped and not rows:
        raise ValueError("No readable earthquake rows in damaged catalogue response")
    return rows, dict(total_features=len(features), matches=len(rows), excluded_by_type=excluded,
                      skipped_count=len(skipped), skipped=skipped, partial=bool(skipped), paging_complete=True)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("start", help="first NZ date YYYY-MM-DD")
    parser.add_argument("--end", help="inclusive last NZ date, default first day")
    parser.add_argument("--min-mag", type=float, help="inclusive minimum magnitude")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    url = URL
    try:
        args = parser.parse_args(argv)
        url, start, end = request(args)
        data = catalogue(url)
        rows, summary = parse(data, start, end, args)
        latest = max((r["origin_utc"] for r in rows), default=None)
        meta = provenance(url, "GeoNet", licence="CC BY 3.0 New Zealand", latest_data=latest)
        meta.update(summary, start_utc=utc(start), end_exclusive_utc=utc(end), timezone="Pacific/Auckland",
                    notice=NOTICE)
        if not summary["total_features"]:
            meta["notice"] += " No earthquakes listed for this query. Other events unknown."
        if args.format == "geojson":
            return geojson_envelope([dict(type="Feature", id=r["public_id"], properties=r,
                                          geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                     for r in rows], meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, "GeoNet"))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(url, "GeoNet"), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), provenance(url, "GeoNet"))


def main(argv):
    data = run(argv)
    code = data.get("error", {}).get("code", 0)
    if "--json" in argv or "--format" in argv or any(a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif code:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("GeoNet", meta["source_url"], "| retrieved", meta["retrieved_at"])
        print(f"{meta['matches']} earthquakes from {meta['total_features']} features | one response")
        print(meta["notice"], "Excluded types", meta["excluded_by_type"])
        for item in meta["skipped"]:
            print("Partial result, skipped", item)
        for r in data["results"]:
            print("{origin_nz} | {public_id} | M {magnitude} {magnitude_type} | depth {depth_km} km | "
                  "{latitude}, {longitude} | {evaluation_status}".format(
                      **{k: v if v is not None else "unknown" for k, v in r.items()}))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
