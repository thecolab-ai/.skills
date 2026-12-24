#!/usr/bin/env python3
"""Look up historical Brisbane City Council ferry terminal facilities."""
import argparse
import json
import re
import html
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch  # noqa: E402
from provenance import add_spatial_arguments, error_envelope, geojson_envelope, provenance, result_envelope

DATASET = "ferry-terminals"
SOURCE = "https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/" + DATASET
RECORDS = SOURCE + "/records?limit=100"
PUBLISHER = "Brisbane City Council"
ACCESS = "https://translink.com.au/travel-with-us/accessibility/accessible-services"
AEST = timezone(timedelta(hours=10))
CAVEAT = ("Historical terminal inspections, not vessel access or current conditions. "
          "Read Translink service information separately. Ramp gradients vary with tides. "
          "Some toilets are aboard vessels or nearby. No live status or navigation. Brisbane AEST (UTC+10).")
FIELDS = ("description", "streetname", "suburb", "service_type", "access_notes", "lift_access",
          "gangway_level_landing", "braille_signage_present", "seat_present", "drinking_fountain_present",
          "parking", "accessible_parking", "accessible_loading_zone", "bike_rack", "toilet",
          "accessible_toilet", "nearby_bus_services")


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


def parse(catalogue, data, today):
    default, custom = catalogue["metas"]["default"], catalogue["metas"]["custom"]
    if catalogue["dataset_id"] != DATASET or default["license"] != "CC BY 4.0":
        raise ValueError("unexpected dataset or licence")
    updated = date.fromisoformat(custom["last-updated-custom"])
    due = date.fromisoformat(custom["update-due-custom"])
    snapshot = date.fromisoformat(custom["data-temporal-coverage-to-custom"])
    if not snapshot <= updated <= today or due < updated:
        raise ValueError(f"stale or unexpected annual data ({snapshot}, updated {updated}, due {due})")
    raw = data["results"]
    if (not isinstance(raw, list) or not raw or len(raw) != data["total_count"]
            or len(raw) != default["records_count"] or len(raw) > 100):
        raise ValueError("missing or paged terminal list")
    rows = []
    ids = set()
    for r in raw:
        stop = r["hastus"]
        if (not re.fullmatch(r"[0-9]{6}", stop) or stop in ids
                or r["url_terminal_query"] != "https://jp.translink.com.au/plan-your-journey/stops/" + stop):
            raise ValueError("invalid or duplicate terminal ID")
        ids.add(stop)
        point = r["geo_point_2d"]
        lon, lat = point["lon"], point["lat"]
        if not (152 < lon < 154 and -28 < lat < -27):
            raise ValueError("unexpected terminal point")
        inspected = datetime.fromisoformat(r["last_inspection_date"].replace("Z", "+00:00"))
        if inspected.tzinfo is None or inspected.astimezone(AEST).date() > snapshot:
            raise ValueError("invalid inspection date")
        if (not all(isinstance(r[k], str) and r[k].strip() for k in FIELDS)
                or type(r["boarding_gates"]) is not int or r["boarding_gates"] < 1):
            raise ValueError("missing terminal details")
        rows.append(dict({k: r[k] for k in FIELDS}, stop_id=stop, longitude=lon, latitude=lat,
                         inspected=inspected.astimezone(AEST).date().isoformat(),
                         boarding_gates=r["boarding_gates"], stop_url=r["url_terminal_query"]))
    return rows, snapshot, updated, due


def service_notes(page):
    sections = re.findall(r"<h2>Ferries</h2>(.*?)</div>", page, re.S)
    if len(sections) != 1 or "</html>" not in page:
        raise ValueError("missing Translink ferry information")
    body = sections[0]
    values = [html.unescape(re.sub(r"<[^>]*>", "", p)).strip() for p in re.findall(r"<p>(.*?)</p>", body, re.S)]
    if (len(values) != 4 or body.count("<p") != 4 or "<h3>CityCat terminals</h3>" not in body
            or not all(label in line for label, line in zip(
                ("CityCat", "Cross River Ferry", "Bay Island", "CityCat terminals"), values))):
        raise ValueError("changed Translink ferry information")
    return dict(publisher="Translink, State of Queensland", source_url=ACCESS, latest_data=None,
                licence="See https://translink.com.au/legal/copyright", citycat=values[0],
                cross_river=values[1], terminals=values[3])


def search(args):
    query = plain(args.query) if args.query is not None else None
    if query == "" or not (query or args.bbox):
        raise InputError("provide a terminal name, suburb, stop ID or --bbox")
    opts = dict(allowed_hosts={"data.brisbane.qld.gov.au"}, timeout=12, max_bytes=500000)
    today = datetime.now(AEST).date()
    rows, snapshot, updated, due = parse(nzfetch.fetch_json(SOURCE, **opts),
                                         nzfetch.fetch_json(RECORDS, **opts), today)
    matches = []
    for row in rows:
        if query and args.query.strip() != row["stop_id"] and not any(
                query in plain(row[k]) for k in ("description", "suburb")):
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
                continue
        matches.append(row)
    if not matches:
        raise InputError("no matching terminal in the council dataset")
    translink = service_notes(nzfetch.fetch_text(ACCESS, allowed_hosts={"translink.com.au"},
                                                 timeout=12, max_bytes=500000))
    meta = provenance(SOURCE, PUBLISHER, licence="CC BY 4.0 (terminal records only)", latest_data=snapshot.isoformat())
    meta.update(source_rows=len(rows), matched=len(matches), returned=len(matches), complete=True,
                dataset_updated=updated.isoformat(), update_due=due.isoformat(), translink=translink, caveat=CAVEAT)
    if today > due or (today - snapshot).days > 400:
        meta["caveat"] += " Stale council snapshot. Current details unknown."
    if args.format == "geojson":
        return geojson_envelope([{"type": "Feature", "properties": r,
                                  "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]}}
                                 for r in matches], meta)
    return result_envelope(matches, meta)


def display(payload):
    meta = payload["meta"]
    print(f"{PUBLISHER} | Matches {meta['matched']} of {meta['source_rows']} | snapshot {meta['latest_data']}")
    print(SOURCE, "| retrieved", meta["retrieved_at"])
    print(meta["caveat"])
    notes = meta["translink"]
    print(notes["publisher"], "| undated |", notes["source_url"])
    for key in ("citycat", "cross_river", "terminals"):
        print(notes[key])
    for row in payload["results"]:
        print("\n" + row["description"], "|", row["stop_url"], "| inspected", row["inspected"])
        for key in (*FIELDS[1:], "boarding_gates"):
            print("Street" if key == "streetname" else key.replace("_", " ").capitalize(), "|", row[key])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    cmd = parser.add_subparsers(required=True).add_parser("search", allow_abbrev=False)
    cmd.add_argument("query", nargs="?", help="part of name or suburb, or exact Translink stop ID")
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
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        code, message = 6, f"ferry data error: {exc}"
    if machine:
        print(json.dumps(error_envelope(code, message, provenance(SOURCE, PUBLISHER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
