#!/usr/bin/env python3
"""Find New Zealand Waitomo locations by published fuel or facility flags."""
import html
import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

URL = "https://waitomogroup.co.nz/fuel-stop-finder"
OWNER = "Waitomo Group Limited"
SERVICES = {"91": ("UNLEADED91", "Unleaded 91"), "95": ("PREMIUM95", "Premium 95"),
            "diesel": ("DIESEL", "Diesel"), "goclear": ("GLCLEAR", "GoClear"),
            "high-flow": ("HIGHFLOW", "High-flow Diesel"), "carwash": ("CARWASH", "Carwash"),
            "ev": ("EV", "EV charger"), "hydrogen": ("HYDROGEN", "Hydrogen")}
TYPES = {"DIESELONLY": "Diesel Stop", "SERVICESTATION": "Service Station", "OPENINGSOON": "Opening soon"}
MIN_SITES = 95
NOTICE = ("Directory only. Includes sites marked opening soon. Publication date, current operation, "
          "fuel stock and equipment status unknown. Unlisted features are unconfirmed. "
          "Diesel Stop is a site label, not a fuel list.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def string(raw, key, required=False):
    value = raw[key]
    require(isinstance(value, str) or (not required and value is None), f"Invalid {key}")
    value = " ".join((value or "").split())
    require(value or not required, f"Missing {key}")
    return value or None


def record(raw):
    name = string(raw, "TITLE", True)
    site = string(raw, "REFTITLE", True)
    require(re.fullmatch(r"[a-z0-9-]+", site), "Invalid site ID")
    lon, lat = raw["LONGITUDE"], raw["LATITUDE"]
    require(type(lon) in (float, int) and type(lat) in (float, int) and 165 < lon < 179 and -48 < lat < -33,
            "Invalid New Zealand map location")
    flags = {**dict(SERVICES.values()), **TYPES}
    require(all(raw[k] in ("0", "1") for k in flags), "Missing or invalid finder flag")
    services = [label for key, label in SERVICES.values() if raw[key] == "1"]
    return dict(site=site, name=name, address=string(raw, "ADDRESS", True), suburb=string(raw, "SUBURB"),
                town=string(raw, "TOWN"), region=string(raw, "REGION"), longitude=lon, latitude=lat,
                listed_services=services, opening_soon=raw["OPENINGSOON"] == "1",
                site_labels=[v for k, v in TYPES.items() if raw[k] == "1"])


def parse(page):
    require(page.rstrip().lower().endswith("</html>") and not re.search(r'rel="next"|[?&]page=', page),
            "Truncated or paginated fuel finder")
    empty_page.whole_list(page)
    labels = re.findall(r'<label for="([A-Z0-9]+)">([^<]+)</label>', page)
    for pair in (*SERVICES.values(), *TYPES.items()):
        require(labels.count(pair) == 1, f"Changed finder label for {pair[0]}")
    raw, = re.findall(r"\bvar stockists\s*=\s*(\[.*?\]);\s*</script>", page, re.S)
    values = empty_page.no_error(json.loads(raw))
    require(isinstance(values, list) and len(values) >= MIN_SITES, "Unexpectedly short Waitomo inventory")
    rows = [record(entry) for entry in values]
    for field in ("name", "site"):
        require(len({r[field] for r in rows}) == len(rows), f"Repeated site {field}")
    return rows


def matches(row, args):
    if args.query and not any(plain(args.query.strip()) in plain(row[k] or "")
                              for k in ("name", "address", "suburb", "town", "region")):
        return False
    if args.bbox:
        west, south, east, north = args.bbox
        if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
            return False
    return all(SERVICES[s][1] in row["listed_services"] for s in args.service)


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="part of name, address, suburb, town or region")
    parser.add_argument("--service", choices=SERVICES, action="append", default=[], help="repeat to require all")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    try:
        args = parser.parse_args(argv)
        if args.query is not None and not any(c.isalnum() for c in args.query):
            raise InputError("Supply location text")
        if not (args.query or args.service or args.bbox):
            raise InputError("Choose --query, --service or --bbox")
        page = nzfetch.fetch_text(URL, allowed_hosts={"waitomogroup.co.nz", "www.waitomogroup.co.nz"},
                                 timeout=12, max_bytes=1_000_000, same_page=True)
        rows = parse(page)
        selected = [r for r in rows if matches(r, args)]
        if not selected:
            raise InputError("No matching listing in this selection. Services and availability unknown.")
        meta = provenance(URL, OWNER, licence="Copyright Waitomo Group Limited")
        meta.update(total=len(rows), returned=len(selected), paging_complete=True, page_updated=None,
                    opening_soon_returned=sum(r["opening_soon"] for r in selected),
                    notice=NOTICE)
        if args.format == "geojson":
            return geojson_envelope([dict(type="Feature", properties=r,
                                          geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                     for r in selected], meta)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        return error_envelope(6, f"Cannot verify Waitomo directory: {exc}", provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    code = data.get("error", {}).get("code", 0)
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
    elif code:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(f"© {OWNER} | {URL} | retrieved {m['retrieved_at']}")
        print(f"{m['returned']}/{m['total']} sites. {m['notice']}")
        for r in data["results"]:
            place = ", ".join(filter(None, (r["address"], r["suburb"], r["town"], r["region"])))
            print(" | ".join([r["name"], *r["site_labels"], place]))
            print("  Listed:", ", ".join(r["listed_services"]) or "unknown")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
