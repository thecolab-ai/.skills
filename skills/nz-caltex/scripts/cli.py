#!/usr/bin/env python3
"""Find New Zealand Caltex truck stops and service stations."""
import html
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.caltex.co.nz/find-a-station"
OWNER = "Z Energy Limited (Caltex NZ)"
MIN_SITES = 145
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
KINDS = {"service-station": "Service station", "truck-stop": "Truck stop"}
NOTICE = ("Standard weekly hours only, sometimes ambiguous or old. Keep any closure notice with the listing. "
          "Holiday hours, current operation, stock and unlisted facilities unknown. "
          "A station and a truck stop can share a name but have different hours or addresses.")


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


def edited_at(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(dt.tzinfo and 2000 <= dt.year and dt <= datetime.now(timezone.utc) + timedelta(minutes=5),
            "Invalid station edit date")
    return dt.astimezone(timezone.utc)


def record(raw):
    loc = raw["location"]
    lon, lat = float(string(loc, "longitude", True)), float(string(loc, "latitude", True))
    require(165 < lon < 179 and -48 < lat < -33, "Invalid New Zealand station location")
    require(raw["brand"] == "Caltex" and KINDS[raw["type_slug"]] == raw["type"], "Unknown station type")
    path = string(raw, "link", True)
    require(re.fullmatch("/find-a-station/station/[a-z0-9-]+", path), "Invalid locator path")
    active = raw["is_active"]
    closure = string(raw, "closed_message")
    require(type(active) is int and active in (0, 1) and (active or closure), "Missing closure information")
    hours = raw["opening_hours"]
    require(isinstance(hours, list) and len(hours) == 7 and {h["day"] for h in hours} == set(DAYS),
            "Expected one entry per weekday")
    week = {h["day"]: string(h, "hours", True) for h in hours}
    require(isinstance(raw["services"], list), "Missing service list")
    services = [string(item, "name", True) for item in raw["services"]]
    require(len(services) == len(set(services)), "Repeated facility")
    fuels = raw.get("fuels", [])
    require(isinstance(fuels, list), "Invalid fuel list")
    pump = raw.get("pay_at_pump_247")
    require(pump is None or (type(pump) is int and pump in (0, 1)), "Invalid pay at pump flag")
    return dict(name=string(raw, "name", True), station_type=raw["type"], address=string(loc, "address", True),
                suburb=string(loc, "suburb"), city=string(loc, "city", True), region=string(loc, "region", True),
                phone=string(raw, "phone") if "phone" in raw else None,
                listed_fuels=[string(item, "name", True) for item in fuels],
                pay_at_pump_247=bool(pump) if pump is not None else None,
                longitude=lon, latitude=lat, closure_notice=closure, public_notes=string(raw, "public_notes"),
                weekly_hours=None if closure else {d: week[d] for d in DAYS}, listed_services=services,
                last_edited_utc=edited_at(string(raw, "last_edited", True)).isoformat())


def parse(page, skipped=None):
    require(page.rstrip().lower().endswith("</html>") and not re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=""", page, re.I),
            "Truncated or paginated locator")
    marker = """__PROPS['locator']['Locator'] = {"stations":"""
    require(page.count(marker) == 1, "Expected one station list")
    station_data = page.split(marker, 1)[1]
    values, end = json.JSONDecoder().raw_decode(station_data)
    require(station_data[end:].startswith(',"title":"Find a station","filterOptions":'), "Locator shape changed")
    require(isinstance(values, list) and len(values) >= MIN_SITES, "Unexpectedly short station directory")
    if skipped is None:
        skipped = []
    rows, seen = [], set()
    for index, entry in enumerate(values, 1):
        kind = entry.get("type") if isinstance(entry, dict) else None
        link = entry.get("link") if isinstance(entry, dict) else None
        if kind in KINDS.values() and isinstance(link, str) and link.strip():
            key = link.strip(), kind
            require(key not in seen, "Repeated station record")
            seen.add(key)
        try:
            row = record(entry)
        except (ValueError, KeyError, TypeError, OverflowError):
            name = entry.get("name") if isinstance(entry, dict) else None
            label = name.strip() if isinstance(name, str) and name.strip() else f"record {index}"
            skipped.append(f"{label} ({kind})" if kind in KINDS.values() else label)
            continue
        rows.append(row)
    require(rows, "No verifiable stations")
    require({v.get("type") for v in values if isinstance(v, dict) and isinstance(v.get("type"), str)}
            >= set(KINDS.values()), "Missing station category")
    latest = max(r["last_edited_utc"] for r in rows)
    return rows, latest


def place_key(value):
    return re.sub(r"\bwanganui\b", "whanganui", value)


def matches(row, args):
    if args.query:
        term = plain(args.query)
        alias = place_key(term)
        # A town search should not return the entire Manawatū-Whanganui region.
        fields = ("name", "address", "suburb", "city")
        if alias != "whanganui":
            fields += ("region",)
        values = (plain(row[k]) for k in fields)
        if not any(term in value or alias in place_key(value) for value in values):
            return False
    if args.bbox:
        west, south, east, north = args.bbox
        if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
            return False
    if args.kind and row["station_type"] != KINDS[args.kind]:
        return False
    return all(label in {plain(s) for s in row["listed_services"]} for label in args.service)


def fetch_text():
    body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.caltex.co.nz"}, timeout=12, max_bytes=1_000_000)
    if final.split("#", 1)[0].removesuffix("/") != URL:
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="part of name, address, suburb, city or region")
    parser.add_argument("--kind", choices=KINDS)
    parser.add_argument("--service", action="append", default=[], help="exact facility label, repeat to require all")
    parser.add_argument("--json", action="store_true")
    add_spatial_arguments(parser)
    skipped = []
    try:
        args = parser.parse_args(argv)
        for text in [*args.service, *([args.query] if args.query is not None else [])]:
            if not any(c.isalnum() for c in plain(text)):
                raise InputError("Supply location or facility text")
        if not (args.query or args.kind or args.service or args.bbox):
            raise InputError("Choose --query, --kind, --service or --bbox")
        page = fetch_text()
        rows, latest = parse(page, skipped)
        labels = sorted({s for row in rows for s in row["listed_services"]})
        args.service = [plain(s.strip()) for s in args.service]
        if "AdBlue Diesel Exhaust Fluid" in labels:
            args.service = ["adblue diesel exhaust fluid" if s == "adblue" else s for s in args.service]
        if set(args.service) - {plain(s) for s in labels}:
            require(not skipped, "Cannot verify facility labels in an incomplete directory")
            raise InputError("Unknown service. Listed labels: " + ", ".join(labels))
        selected = [r for r in rows if matches(r, args)]
        require(selected or not skipped, "Cannot verify the selection in an incomplete directory")
        if not selected and args.query:
            raise InputError("No matching location in this selection. Services unknown.")
        meta = provenance(URL, OWNER, latest_data=latest)
        meta.update(total=len(rows) + len(skipped), returned=len(selected), paging_complete=True, time_zone="Pacific/Auckland",
                    skipped_count=len(skipped), skipped=skipped,
                    closure_notices_returned=sum(bool(r["closure_notice"]) for r in selected),
                    notice=NOTICE if selected else NOTICE + " No matching listings. Availability unknown.")
        if skipped:
            meta["notice"] += f" Skipped {len(skipped)} unverifiable listings: " + ", ".join(skipped)
        cutoff = datetime.now(timezone.utc) - timedelta(days=180)
        if any(datetime.fromisoformat(r["last_edited_utc"]) < cutoff for r in selected):
            meta["notice"] += " Some selected listings were edited over 180 days ago."
        if args.format == "geojson":
            return geojson_envelope([dict(type="Feature", properties=r,
                                          geometry=dict(type="Point", coordinates=[r["longitude"], r["latitude"]]))
                                     for r in selected], meta)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, f"Unexpected locator response: {exc}", provenance(URL, OWNER),
                              retry_after=exc.retry_after)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        meta = provenance(URL, OWNER)
        meta.update(skipped_count=len(skipped), skipped=skipped)
        message = f"Cannot verify Caltex directory: {exc}"
        if skipped:
            message += f". Skipped {len(skipped)} listings: " + ", ".join(skipped)
        return error_envelope(6, message, meta)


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
        print(f"{m['returned']}/{m['total']} listings | latest edit {m.get('latest_data', 'unknown')} | Pacific/Auckland")
        print(m["notice"])
        for r in data["results"]:
            place = ", ".join(filter(None, (r["address"], r["suburb"], r["city"], r["region"])))
            print(" | ".join([r["name"], r["station_type"], place, "edited " + r["last_edited_utc"]]))
            print("  Phone:", r["phone"] or "unknown")
            print("  Listed fuels:", ", ".join(r["listed_fuels"]) or "unknown")
            if r["pay_at_pump_247"]:
                print("  24/7 pay at pump listed")
            if r["closure_notice"]:
                print("  Closure notice:", r["closure_notice"])
            else:
                print("  " + " | ".join(f"{d} {hours}" for d, hours in r["weekly_hours"].items()))
            if r["public_notes"]:
                print("  Notes:", r["public_notes"])
            print("  Listed services:", ", ".join(r["listed_services"]) or "unknown")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
