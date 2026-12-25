#!/usr/bin/env python3
"""Read the public Adelaide Metro service finder by facility type."""
import unicodedata
import re
import html
import argparse
import json
import sys
from pathlib import Path

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "search.adelaidemetro.com.au"
URL = ("https://search.adelaidemetro.com.au/s/search.json?collection=diat~sp-adl-metro-service-finder"
       "&query=%21padrenull&form=geojson&profile=geo&origin=-34.9285%2C138.6007")
FINDER = "https://www.adelaidemetro.com.au/how-to-use-public-transport/retailers-and-facilities"
INDEX = "https://www.adelaidemetro.com.au/funnelback/products-services-csv-listing/_nocache?id=0"
OWNER = "Adelaide Metro, Department for Infrastructure and Transport, South Australia"
LICENCE = "CC BY 3.0 Australia, exclusions apply"
SERVICES = {"park-ride": "ParkNRide", "parking": "CarParking", "accessible-parking": "AccessibleCarParking",
            "bike-cage": "BikeCages", "bike-locker": "BikeLockers", "toilet": "PublicToilets",
            "buy": "BuyMetroCards", "recharge": "RechargeMetroCards"}
OTHER = {"PublicPhones", "InfoBars", "StreetArt", "DigitalKiosks", "BusDepots", "TrainDepots", "TramDepots"}
UNKNOWN_RECHARGE = {"RechargeMetroCards]", "rechargeMetroCards"}
WARNING = ("Undated directory. Current services, availability and opening hours unknown. "
           "Counts refer to map listings, not distinct locations or spaces.")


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


def clean(s):
    if not isinstance(s, str) or not s.strip():
        raise ValueError("Missing or invalid map label")
    return " ".join(s.split())


def listings(packet):
    records, summary = packet["results"], packet["resultsSummary"]
    if (not isinstance(records, list) or summary["estimatedCounts"] is not False
            or (summary["currStart"] != 1 and (records or summary["currStart"] != 0)) or summary["nextStart"] is not None
            or summary["partiallyMatching"] or summary["collapsed"]
            or any(summary[k] != len(records) for k in ("totalMatching", "fullyMatching", "currEnd"))):
        raise ValueError("Incomplete or paginated service finder")
    rows = []
    skipped = set()
    for rank, record in enumerate(records, 1):
        info = record["listMetadata"]
        if (record["rank"] != rank or record["documentVisibleToUser"] is not True
                or not isinstance(info, dict)):
            raise ValueError("Unexpected search record")
        title = clean(record["title"])
        if title == INDEX and not {"Category", "LatLong", "Address", "t"}.intersection(info):
            skipped.add(title)
            continue
        if title == "Title" and all(info[k] == [k] for k in ("Category", "LatLong", "Address")):
            skipped.add(title)
            continue
        if any(not isinstance(info[k], list) or len(info[k]) != 1 for k in ("LatLong", "Address", "t")):
            raise ValueError("Missing or ambiguous facility fields")
        categories = info["Category"]
        if not isinstance(categories, list) or not categories or title != clean(info["t"][0]):
            raise ValueError("Missing category or inconsistent name")
        unknown = set(categories) - set(SERVICES.values()) - OTHER
        if unknown - UNKNOWN_RECHARGE:
            raise ValueError("Unexpected category, check the map")
        lat, lon = map(float, clean(info["LatLong"][0]).split(";"))
        if not (-39 < lat < -31 and 135 < lon < 142):
            raise ValueError("Unexpected map location or coordinates")
        rows.append(dict(name=title, address=clean(info["Address"][0]), latitude=lat, longitude=lon,
                         categories=[c for c in categories if c not in unknown], unverified_labels=sorted(unknown)))
    if len(rows) + len(skipped) != len(records):
        raise ValueError("No map listings or duplicate non-site record")
    if records and not rows:
        raise ValueError("The finder returned records but no facilities")
    return rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("service", choices=SERVICES)
    parser.add_argument("--search", type=str.strip, help="text in name or address")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not plain(args.search):
            raise InputError("Supply a non-empty search string")
        data = empty_page.no_error(nzfetch.fetch_json(URL, allowed_hosts={HOST}, timeout=18, max_bytes=4_500_000, same_page=True))
        packet = data["response"]["resultPacket"]
        if data.get("error") or data.get("errors"):
            raise ValueError("The service finder reports an error")
        rows = listings(packet)
        service = SERVICES[args.service]
        matches = []
        unknown = 0
        for row in rows:
            if args.search and not any(plain(args.search) in plain(row[k]) for k in ("name", "address")):
                continue
            if args.bbox:
                west, south, east, north = args.bbox
                if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
                    continue
            if service in row["categories"]:
                matches.append(row)
            elif args.service == "recharge" and row["unverified_labels"]:
                unknown += 1
        warning = WARNING
        if unknown:
            warning += f" Excluded {unknown} listings with unverified recharge labels."
        meta = provenance(URL, OWNER, licence=LICENCE)
        meta.update(finder=FINDER, service=service, latest_data=None, warning=warning, crs="WGS84",
                    index_count=len(packet["results"]), total_listings=len(rows), returned=len(matches),
                    service_total=sum(service in r["categories"] for r in rows),
                    unverified_matches=unknown, partial=bool(unknown), paging_complete=True)
        if not rows:
            meta["warning"] += " No facilities listed by the finder. Coverage unknown."
        elif not matches and unknown:
            return error_envelope(6, "No verified match, and some matching listings have unreadable labels. " + warning, meta)
        elif not matches:
            raise InputError("No matching verified listing. " + warning)
        matches.sort(key=lambda r: (r["name"].casefold(), r["address"]))
        if args.format == "geojson":
            return geojson_envelope([dict(type="Feature", properties=r,
                                          geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                     for r in matches], meta)
        return result_envelope(matches, meta)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        code, message = 6, f"Cannot verify Adelaide Metro map: {exc}"
    return error_envelope(code, message, meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv or any(arg == "--format" or arg.startswith("--format=") for arg in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | retrieved {m['retrieved_at']} | {URL}")
        print(f"{m['returned']} of {m['service_total']} {m['service']} | {m['total_listings']} map listings | {m['warning']}")
        for row in data["results"]:
            print(row["name"], row["address"], ", ".join(row["categories"]), sep=" | ")
            if row["unverified_labels"]:
                print("  Unverified:", ", ".join(row["unverified_labels"]))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
