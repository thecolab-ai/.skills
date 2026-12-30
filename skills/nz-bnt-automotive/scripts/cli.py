#!/usr/bin/env python3
"""Read the public BNT Automotive NZ store locator."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import (add_spatial_arguments, error_envelope, geojson_envelope,
                        provenance, result_envelope)

BASE = "https://bntnz.co.nz"
URL = BASE + "/store-locator/json"
NOTE = ("Undated locator. Regular hours in Pacific/Auckland time. Unlisted days, "
        "holiday hours and current opening unknown. Addresses and map pins as supplied.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def matches(row, term):
    name = plain(row["name"])
    address = plain(row["address"])
    # The locator uses Wanganui, both Hawke's and Hawkes's Bay, and some
    # northern postcodes have lost their leading zero.
    if term in name or term in address or term in name.replace("wanganui", "whanganui"):
        return True
    address = address.replace("hawkess bay", "hawkes bay")
    term = term.replace("hawkess bay", "hawkes bay")
    # Keep a bare Whanganui lookup local to the town.
    if " " in term:
        term = term.replace("whanganui", "wanganui")
    if not re.search(r"\b0[0-9]{3}\b", term):
        return term in address
    padded = re.sub(r" ([0-9]{3}) new zealand$", r" 0\1 new zealand", address)
    return term in address or term in padded


def field(properties, key):
    value = properties.get(key)
    if not isinstance(value, str) or "\ufffd" in value or re.search(r"<(script|style)\b", value, re.I):
        raise ValueError(f"Invalid {key}")
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())
    if not text:
        raise ValueError(f"Missing {key}")
    return text


def store(feature):
    if not isinstance(feature, dict) or feature.get("type") != "Feature":
        raise ValueError("Invalid feature")
    geometry, p = feature.get("geometry"), feature.get("properties")
    if not isinstance(geometry, dict) or geometry.get("type") != "Point" or not isinstance(p, dict):
        raise ValueError("Missing point or store properties")
    xy = geometry.get("coordinates")
    if not (isinstance(xy, list) and len(xy) == 2 and all(type(n) in (float, int) for n in xy)
            and 165 <= xy[0] <= 180 and -48 <= xy[1] <= -33):
        raise ValueError("Invalid NZ locator coordinates")
    address = field(p, "description")
    phone = field(p, "gsl_props_phone_rendered")
    hours = field(p, "open_hours")
    if ('class="thoroughfare"' not in p["description"] or not address.endswith("New Zealand")
            or not re.fullmatch(r"[0-9]{9,11}", phone.replace(" ", ""))
            or not re.search(r"Mon|Closed", hours, re.I)):
        raise ValueError("Unexpected address, phone or hours")
    path = p.get("Path")
    url = BASE + path if isinstance(path, str) and re.fullmatch(r"/bnt-(?:[a-z0-9-]|%[0-9A-Fa-f]{2})+", path) else None
    return dict(name=field(p, "name"), address=address, phone=phone, hours=hours, url=url,
                longitude=xy[0], latitude=xy[1])


def parse(data, skipped=None):
    if not isinstance(data, dict) or set(data) != {"type", "features"} or data["type"] != "FeatureCollection":
        raise ValueError("Expected the unpaged BNT FeatureCollection")
    if not isinstance(data["features"], list):
        raise ValueError("Invalid locator features")
    if skipped is None:
        skipped = []
    names = []
    for feature in data["features"]:
        props = feature.get("properties") if isinstance(feature, dict) else None
        try:
            names.append(field(props, "name") if isinstance(props, dict) else None)
        except ValueError:
            names.append(None)
    counts = Counter(map(plain, names))
    rows = []
    for pos, (feature, name) in enumerate(zip(data["features"], names), 1):
        try:
            if name and counts[plain(name)] > 1:
                raise ValueError("Duplicate store")
            rows.append(store(feature))
        except ValueError as exc:
            skipped.append(dict(position=pos, name=name, reason=str(exc)))
    if skipped and not rows:
        raise ValueError(f"No verifiable stores. Skipped {len(skipped)}: {skipped}")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--find", help="part of a store name or address")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)

    def meta():
        return provenance(URL, "BNT Automotive")

    try:
        args = parser.parse_args(argv)
        term = plain(args.find.strip()) if args.find is not None else ""
        if args.find is not None and not term:
            raise Invalid("Supply a nonblank search term")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=["bntnz.co.nz"], timeout=15, max_bytes=500_000,
                                            accept="application/json,*/*", expect_json=True)
        if final.rstrip("/") != URL.rstrip("/"):
            raise ValueError("Unexpected redirect away from the requested source")
        skipped = []
        rows = parse(json.loads(body.decode("utf-8")), skipped)
        selected = [r for r in rows if matches(r, term)]
        if rows and not selected and not skipped:
            raise Invalid("No matching BNT name or address")
        if args.bbox:
            west, south, east, north = args.bbox
            selected = [r for r in selected if west <= r["longitude"] <= east and south <= r["latitude"] <= north]
        if skipped and not selected:
            raise ValueError(f"Cannot verify matches in partial locator. Skipped {len(skipped)}: {skipped}")
        info = dict(meta(), total=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, note=NOTE)
        if not rows:
            info["note"] += " None listed. Store locations and hours unknown."
        if args.format == "geojson":
            return geojson_envelope([
                dict(type="Feature", properties=r,
                     geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                for r in selected], info)
        return result_envelope(selected, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code = 6
        return error_envelope(code, f"{exc} Cloud access can fail. Try a NZ home connection.",
                              meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv or any(a == "--format" or a.startswith("--format=") for a in argv):
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("BNT Automotive", info["returned"], "of", info["total"], "locator stores")
        print(info["note"])
        if info["partial"]:
            print("Partial results. Skipped", info["skipped_count"], info["skipped"])
        for row in data["results"]:
            print(row["name"], "•", row["address"], "•", row["phone"])
            print(row["hours"], "• WGS84 lon, lat", row["longitude"], row["latitude"])
            if row["url"]:
                print(row["url"])
        print(URL, "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
