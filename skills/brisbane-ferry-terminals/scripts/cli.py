#!/usr/bin/env python3
"""Look up historical Brisbane City Council ferry terminal facilities."""
import argparse
import html
import json
import math
import re
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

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
          "Gangway dimensions are council values with unspecified units. "
          "Some toilets are aboard vessels or nearby. No live status or navigation. Brisbane AEST (UTC+10).")
FIELDS = ("description", "streetname", "suburb", "service_type", "access_notes", "lift_access",
          "gangway_level_landing", "braille_signage_present", "seat_present", "drinking_fountain_present",
          "parking", "accessible_parking", "accessible_loading_zone", "bike_rack", "toilet",
          "accessible_toilet", "nearby_bus_services")
ACCESS_FIELDS = ("accessibility", "dda_compliant", "tgsi_present", "emergency_call_point")
DIMENSIONS = ("gangway_width", "gangway_length")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def place(text):
    """Expand common address tokens for comparison only."""
    value = re.sub(r"\bmt\.?(?= )", "mount", plain(text))
    value = re.sub(r"\bst\.(?= )", "st", value)
    suffixes = {"rd": "road", "st": "street", "dr": "drive", "tce": "terrace",
                "ave": "avenue", "pde": "parade", "ln": "lane"}
    return re.sub(r"(?<= )(rd|st|dr|tce|ave|pde|ln)\.?(?=$|[,/]| ferry\b)",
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


def fetch_text(url, **options):
    return checked_bytes(url, expect_json=False, **options).decode("utf-8")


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
    if data["total_count"] == 0 and set(data) != {"total_count", "results"}:
        raise ValueError("Unconfirmed empty council response")
    if (not isinstance(raw, list) or type(data["total_count"]) is not int
            or type(default["records_count"]) is not int or len(raw) != data["total_count"]
            or len(raw) != default["records_count"] or len(raw) > 100):
        raise ValueError("missing or paged terminal list")
    ids = Counter(r["hastus"] for r in raw if isinstance(r, dict) and isinstance(r.get("hastus"), str))
    rows, skipped = [], []
    for pos, record in enumerate(raw, 1):
        try:
            rows.append(terminal(record, ids, snapshot))
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as exc:
            stop = record.get("hastus") if isinstance(record, dict) else None
            skipped.append(dict(row=pos, stop_id=stop if isinstance(stop, str) else None, reason=str(exc)))
    return rows, skipped, snapshot, updated, due


def terminal(r, ids, snapshot):
    stop = r["hastus"]
    if (not re.fullmatch(r"[0-9]{6}", stop) or ids[stop] != 1
            or r["url_terminal_query"] != "https://jp.translink.com.au/plan-your-journey/stops/" + stop):
        raise ValueError("invalid or duplicate terminal ID")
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
    for key in ACCESS_FIELDS:
        if r.get(key) is not None and (not isinstance(r[key], str) or not r[key].strip()):
            raise ValueError(f"invalid {key}")
    for key in DIMENSIONS:
        value = r.get(key)
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or value <= 0):
            raise ValueError(f"invalid {key}")
    return dict({k: r.get(k) for k in (*FIELDS, *ACCESS_FIELDS, *DIMENSIONS)},
                stop_id=stop, longitude=lon, latitude=lat, inspected=inspected.astimezone(AEST).date().isoformat(),
                boarding_gates=r["boarding_gates"], stop_url=r["url_terminal_query"])


def service_notes(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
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
    fragment = plain(args.query)
    query = place(args.query) if args.query is not None else None
    if query == "" or not (query or args.bbox):
        raise InputError("provide a terminal name, street, suburb, stop ID or --bbox")
    opts = dict(allowed_hosts={"data.brisbane.qld.gov.au"}, timeout=12, max_bytes=500000)
    today = datetime.now(AEST).date()
    rows, skipped, snapshot, updated, due = parse(fetch_json(SOURCE, **opts), fetch_json(RECORDS, **opts), today)
    matches = []
    for row in rows:
        if query and query != row["stop_id"] and not any(
                fragment in plain(row[k]) or query in place(row[k])
                for k in ("description", "suburb", "streetname")):
            continue
        if args.bbox:
            west, south, east, north = args.bbox
            if not (west <= row["longitude"] <= east and south <= row["latitude"] <= north):
                continue
        matches.append(row)
    if skipped and not matches:
        raise ValueError("Cannot rule out matches among unreadable terminal records")
    if rows and not matches:
        raise InputError("no matching terminal in the council dataset")
    translink = service_notes(fetch_text(ACCESS, allowed_hosts={"translink.com.au"},
                                         timeout=12, max_bytes=500000))
    meta = provenance(SOURCE, PUBLISHER, licence="CC BY 4.0 (terminal records only)", latest_data=snapshot.isoformat())
    meta.update(source_rows=len(rows) + len(skipped), matched=len(matches), returned=len(matches),
                complete=not skipped, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                dataset_updated=updated.isoformat(), update_due=due.isoformat(), translink=translink, caveat=CAVEAT)
    if not rows:
        meta["caveat"] += " No terminals listed. Current service unknown."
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
    if meta["partial"]:
        print("Partial. Skipped", meta["skipped_count"], "records")
        for gap in meta["skipped"]:
            print("Row", gap["row"], "stop", gap["stop_id"], gap["reason"])
    notes = meta["translink"]
    print(notes["publisher"], "| undated |", notes["source_url"])
    for key in ("citycat", "cross_river", "terminals"):
        print(notes[key])
    labels = {"streetname": "Street", "dda_compliant": "DDA compliant (council field)",
              "tgsi_present": "Tactile ground surface indicators"}
    for row in payload["results"]:
        print("\n" + row["description"], "|", row["stop_url"], "| inspected", row["inspected"])
        for key in (*FIELDS[1:], "boarding_gates", *ACCESS_FIELDS, *DIMENSIONS):
            print(labels.get(key, key.replace("_", " ").capitalize()), "|", row[key] or "unknown")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    cmd = parser.add_subparsers(required=True).add_parser("search", allow_abbrev=False)
    cmd.add_argument("query", nargs="?", help="part of name, street or suburb, or exact Translink stop ID")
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
