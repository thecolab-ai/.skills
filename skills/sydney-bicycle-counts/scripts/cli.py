#!/usr/bin/env python3
"""Read City of Sydney peak-hour cycle counts for one survey month."""
import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

HOST = "services1.arcgis.com"
BASE = f"https://{HOST}/cNVyNtjGVZybOQWZ/arcgis/rest/services/Twice_Yearly_Bicycle_Count_"
DATA = BASE + "Data/FeatureServer/0"
SITES = BASE + "Locations/FeatureServer/0"
OWNER = "City of Sydney"
HOURS = ("06", "07", "08", "16", "17", "18")
MONTHS = {"03": "March", "10": "October"}
NOTICE = ("Cyclists counted on one survey day, exact date unknown. Hour starts in Australia/Sydney local time. "
          "Peak hours only, not a daily total. Site labels and positions from the current location layer.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fetch(layer, where, **params):
    url = layer + "/query?" + urlencode(dict(f="json", where=where, **params))
    data = nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=18, max_bytes=2_000_000)
    require(isinstance(data, dict) and "error" not in data and data.get("exceededTransferLimit", False) is False
            and not any(k in data for k in ("next", "nextPage", "nextRecord")), "incomplete ArcGIS response")
    return data


def records(layer, where):
    count = fetch(layer, where, returnCountOnly="true")["count"]
    require(type(count) is int and count >= 0, "unverified record count")
    if layer == DATA and not count:
        raise Invalid("no survey listed for this year")
    data = fetch(layer, where, outFields="*", outSR=4326)
    if layer == SITES:
        require(data["geometryType"] == "esriGeometryPoint" and data["spatialReference"]["wkid"] == 4326,
                "changed site coordinates")
        oid = "OBJECTID"
        fields = dict(SiteID="SmallInteger", Intersection="String")
    else:
        oid = "ObjectId2"
        fields = dict(SiteID="Integer", Year="Integer", Month="String", TotalCount="Integer")
        fields.update({f"Time_{h}00": "Integer" for h in HOURS})
    fields[oid] = "OID"
    require(data["objectIdFieldName"] == oid and {f["name"]: f["type"] for f in data["fields"]}
            == {k: "esriFieldType" + v for k, v in fields.items()}, "changed source columns")
    require(isinstance(data["features"], list) and len(data["features"]) == count > 0, "incomplete source")
    return data["features"]


def site_id(feature):
    a = feature.get("attributes") if isinstance(feature, dict) else None
    site = a.get("SiteID") if isinstance(a, dict) else None
    return site if type(site) is int and site > 0 else None


def survey(observations, locations, year, month):
    skipped, candidates = [], []
    points = {site_id(f): f for f in locations}
    frequencies = Counter(map(site_id, locations))
    for pos, feature in enumerate(observations, 1):
        site = site_id(feature)
        if not site:
            skipped.append(f"year record {pos}: unknown site")
            continue
        a = feature["attributes"]
        period = str(a.get("Month")).strip()
        if a.get("Year") != year or period not in MONTHS.values():
            skipped.append(f"site {site}: unclear survey period")
        elif period == month:
            candidates.append((site, a))
    if not candidates and not skipped:
        raise Invalid("no survey listed for this month")
    counts = Counter(site for site, _ in candidates)
    rows = []
    for site, a in candidates:
        try:
            require(counts[site] == 1, "duplicate survey record")
            require(frequencies[site] == 1, "missing or ambiguous location")
            point = points[site]
            label = point["attributes"]["Intersection"].strip()
            x, y = point["geometry"]["x"], point["geometry"]["y"]
            require(label and type(x) in (float, int) and type(y) in (float, int)
                    and 151 < x < 151.4 and -34 < y < -33.7, "invalid intersection")
            hours = {h + ":00": a[f"Time_{h}00"] for h in HOURS}
            total = a["TotalCount"]
            require(all(type(v) is int and v >= 0 for v in [total, *hours.values()])
                    and total == sum(hours.values()), "invalid or inconsistent counts")
            rows.append(dict(site=site, intersection=label, longitude=x, latitude=y,
                             hourly_cyclists=hours, peak_total=total))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            skipped.append(f"site {site}: {exc}")
    require(rows, "no verifiable survey records")
    return sorted(rows, key=lambda row: row["site"]), skipped


def lookup(args):
    if not re.fullmatch(r"[0-9]{4}-(03|10)", args.survey) or args.survey < "2010-03":
        raise Invalid("use YYYY-03 or YYYY-10 from March 2010")
    if args.site is not None and args.site < 1 or args.street is not None and not args.street.strip():
        raise Invalid("use a positive site or nonblank street")
    year = int(args.survey[:4])
    observations = records(DATA, f"Year={year}")
    locations = records(SITES, "1=1")
    rows, skipped = survey(observations, locations, year, MONTHS[args.survey[-2:]])
    require(args.survey <= datetime.now(timezone.utc).strftime("%Y-%m"), "future survey")
    selected = []
    for r in rows:
        if args.site and r["site"] != args.site:
            continue
        if args.street and args.street.strip().casefold() not in r["intersection"].casefold():
            continue
        if args.bbox:
            w, s, e, n = args.bbox
            if not (w <= r["longitude"] <= e and s <= r["latitude"] <= n):
                continue
        selected.append(r)
    if not selected:
        raise Invalid(f"no verified site matches, counts unknown. Skipped {len(skipped)}: {skipped}")
    meta = provenance(DATA, OWNER, licence="CC BY 4.0", latest_data=args.survey)
    meta.update(locations_url=SITES, year_records=len(observations), total_verified=len(rows),
                returned=len(selected), partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                paging_complete=True, timezone="Australia/Sydney", warning=NOTICE, coordinates="WGS84 degrees")
    if args.format == "geojson":
        return geojson_envelope([dict(type="Feature", properties=r,
                                      geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                 for r in selected], meta)
    return result_envelope(selected, meta)


def display(result):
    m = result["meta"]
    print(OWNER, "CC BY 4.0 | survey", m["latest_data"], "| retrieved", m["retrieved_at"], DATA, SITES)
    print(m["returned"], "of", m["total_verified"], "verified sites | year records", m["year_records"],
          "| all pages read")
    print(NOTICE)
    if m["partial"]:
        print("Partial, skipped", m["skipped_count"], *m["skipped"])
    for r in result["results"]:
        print(r["site"], r["intersection"], f'WGS84 {r["longitude"]}, {r["latitude"]}',
              "peak total", r["peak_total"], "|", *(f"{h} {v}" for h, v in r["hourly_cyclists"].items()))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--survey", required=True, metavar="YYYY-MM")
    parser.add_argument("--site", type=int)
    parser.add_argument("--street")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    machine = "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv)
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, TypeError, AttributeError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = "network error: " if code in (4, 5) else "Cannot confirm bicycle counts: "
        data = error_envelope(code, prefix + str(exc), provenance(DATA, OWNER, licence="CC BY 4.0"),
                              retry_after=getattr(exc, "retry_after", None))
    if machine:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        display(data)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
