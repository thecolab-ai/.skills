#!/usr/bin/env python3
"""Find state and non-state schools listed in the Queensland Schools Directory."""
import html
import unicodedata
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

HOME = "https://schoolsdirectory.eq.edu.au/"
FEEDS = {"state": HOME + "api/search/state", "non-state": HOME + "api/search/nonstate"}
PUBLISHER = "State of Queensland (Department of Education)"
CAVEAT = ("Directory only. No source update date is published, so freshness is unknown. "
          "Does not establish catchments, enrolment eligibility, vacancies or current opening.")
OUTDOOR = "Outdoor and Environmental Education Centre"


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


def totals(html):
    match = re.search(r"In Queensland there are ([0-9,]+) state schools and ([0-9,]+) "
                      r"independent and catholic schools\.", empty_page.visible(html), re.I)
    if not match:
        raise ValueError("directory totals unavailable")
    counts = {sector: int(value.replace(",", "")) for sector, value in zip(FEEDS, match.groups())}
    if not all(counts.values()):
        raise ValueError("the directory says a sector has no schools, which cannot be confirmed")
    return counts


def required(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("missing or invalid school field")
    return value.strip()


def parse_feed(payload, sector, expected):
    if (payload["type"] != "FeatureCollection" or not isinstance(payload["features"], list)
            or any(k in payload for k in ("next", "links", "offset", "error", "errors"))):
        raise ValueError("unexpected, failed or paged school collection")
    schools = []
    for feature in payload["features"]:
        props, geometry = feature["properties"], feature["geometry"]
        if feature["type"] != "Feature" or props["IsOrgUnit"] is not False:
            raise ValueError("unexpected directory entry")
        kind = required(props["CentreType"])
        if (kind in ("NSS", "NSSDE")) != (sector == "non-state"):
            raise ValueError("wrong sector in school feed")
        if kind == "ENEC" and props["SchoolType"] == OUTDOOR:
            continue
        if kind == "ENEC" or props["SchoolType"] == OUTDOOR:
            raise ValueError("ambiguous education centre type")
        code = required(props["CentreCode"])
        if not re.fullmatch("[0-9A-Z]{4}", code):
            raise ValueError("unexpected centre code")
        if not isinstance(props["ActualAddress"], list) or len(props["ActualAddress"]) < 2:
            raise ValueError("missing address lines")
        address = [required(line) for line in props["ActualAddress"]]
        match = re.fullmatch(r"(.+?)\s+([0-9]{4})", address[-1])
        if not match:
            raise ValueError("cannot separate locality and postcode")
        if geometry["type"] != "Point" or not isinstance(geometry["coordinates"], list):
            raise ValueError("unexpected school geometry")
        lon, lat = geometry["coordinates"]
        # The department also lists Norfolk Island Central School.
        if not (isinstance(lon, (float, int)) and isinstance(lat, (float, int))
                and 137 <= lon <= 169 and -30 <= lat <= -9):
            raise ValueError("invalid school coordinates")
        schools.append({
            "code": code, "school": required(props["CentreName"]), "sector": sector,
            "centre_type": required(props["CentreTypeDescription"]), "school_type": required(props["SchoolType"]),
            "year_levels": required(props["YearRange"]), "address": address,
            "locality": match[1], "postcode": match[2], "longitude": lon, "latitude": lat,
            "profile": HOME + "Details/" + code,
        })
    if len(schools) != expected:
        raise ValueError(f"{sector} count mismatch, expected {expected} schools and found {len(schools)}")
    return schools


def search(args):
    terms = (args.name, args.locality, args.postcode, args.code)
    if (not (any(terms) or args.bbox) or any(t is not None and not plain(t) for t in terms[:2])
            or any(t is not None and not t.strip() for t in terms[2:])):
        raise InputError("provide a non-empty --name, --locality, --postcode, --code or --bbox")
    if args.postcode and not re.fullmatch("[0-9]{4}", args.postcode):
        raise InputError("--postcode requires four digits")
    if not 1 <= args.limit <= 2000:
        raise InputError("--limit must be 1 to 2000")
    options = dict(allowed_hosts={"schoolsdirectory.eq.edu.au"}, timeout=12, max_bytes=2_000_000)
    home = nzfetch.fetch_text(HOME, **options, same_page=True)
    counts = totals(home)
    feeds = {args.sector: FEEDS[args.sector]} if args.sector else FEEDS
    schools = []
    for sector, url in feeds.items():
        schools.extend(parse_feed(empty_page.no_error(nzfetch.fetch_json(url, **options, same_page=True)), sector, counts[sector]))
    if len({s["code"] for s in schools}) != len(schools):
        raise ValueError("duplicate school code")
    matches = []
    for school in schools:
        if args.name and plain(args.name) not in plain(school["school"]):
            continue
        if args.code and args.code.strip().upper() != school["code"]:
            continue
        if args.locality and plain(args.locality) != plain(school["locality"]):
            continue
        if args.postcode and args.postcode != school["postcode"]:
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= school["longitude"] <= east and south <= school["latitude"] <= north):
                continue
        matches.append(school)
    if not matches:
        raise InputError("no matching directory school for the specified filters")
    matches.sort(key=lambda s: (s["school"].casefold(), s["code"]))
    kept = matches[:args.limit]
    meta = provenance(HOME, PUBLISHER, licence="CC BY 4.0 with exclusions")
    meta.update(feeds=feeds, directory_totals=counts, source_schools=len(schools), matched=len(matches),
                returned=len(kept), complete=len(matches) == len(kept), caveat=CAVEAT)
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": s,
                                  "geometry": {"type": "Point", "coordinates": [s["longitude"], s["latitude"]]}}
                                 for s in kept], meta)
    return result_envelope(kept, meta)


def display(payload):
    meta = payload["meta"]
    print(f"{PUBLISHER} | {meta['returned']} of {meta['matched']} matching schools")
    print(f"{HOME} (retrieved {meta['retrieved_at']})")
    print(meta["caveat"])
    for school in payload["results"]:
        print(f"\n{school['school']} ({school['code']}) | {school['sector']} | {school['centre_type']}")
        print(school["school_type"], "|", school["year_levels"])
        print(", ".join(school["address"]))
        print(school["profile"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    cmd = parser.add_subparsers(required=True).add_parser("search")
    cmd.add_argument("--name", help="part of school name")
    cmd.add_argument("--locality", help="exact suburb or town in physical address")
    cmd.add_argument("--code", help="exact four-character centre code")
    cmd.add_argument("--postcode")
    cmd.add_argument("--sector", choices=tuple(FEEDS))
    cmd.add_argument("--limit", type=int, default=10)
    cmd.add_argument("--json", action="store_true")
    add_spatial_arguments(cmd)
    machine = any(arg in ("--json", "--format") or arg.startswith("--format=") for arg in argv)
    retry = None
    try:
        payload = search(parser.parse_args(argv))
        if machine:
            print(json.dumps(payload, ensure_ascii=False, allow_nan=False))
        else:
            display(payload)
        return 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"directory data error: {exc}"
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(HOME, PUBLISHER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
