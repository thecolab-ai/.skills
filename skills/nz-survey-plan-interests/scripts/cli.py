#!/usr/bin/env python3
"""List easements, covenants and other non-primary parcels recorded on a New Zealand survey plan."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Herenga ā Nuku Aotearoa, the Outdoor Access Commission"
HOST = "maps.herengaanuku.govt.nz"
SERVICE = f"https://{HOST}/maps/rest/services/Property/MapServer"
AREAS, LINES, PRIMARY, TITLES = 1, 2, 4, 5
FIELDS = ("OBJECTID,id,appellation,affected_surveys,parcel_intent,topology_type,statutory_actions,"
          "land_district,titles,survey_area,calc_area,SHAPE_Length")
PAGE = 1000
MAX_ROWS = 5000
PAUSE = 0.3
# Every type in the two layers on 30 December 2026.
TYPES = ("Covenant - Flat/Crosslease", "Covenant - Land", "Customary Entitlement", "Customary Marine Title Area", "DCDB",
         "Easement", "Esplanade Strip", "Fee Simple Title", "Forestry Right", "Graphical", "Hydro", "Lease",
         "Lease 20 years or More", "Lease Less than 20 years", "Legalisation", "Licence/Permit", "Maori",
         "Marginal Strip - Movable", "Nohoanga (Campsite) Entitlements", "Principal Unit", "Railway", "Railway Strata",
         "Reserve Reclassification", "Restrictive Area", "Road", "Road Strata", "Statutory", "Strata", "Walkway Centreline")
DISTRICTS = ("North Auckland", "South Auckland", "Gisborne", "Hawkes Bay", "Taranaki", "Wellington", "Nelson",
             "Marlborough", "Westland", "Canterbury", "Otago", "Southland")
PLAN = re.compile(r"(DPS|DP|SO|LT|ML|DEED(?: [A-Z]+)?|A|BM|RM|TP|TR)\s*(\d{1,7}(?:/[A-Z0-9]{1,3})?)")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    text = unicodedata.normalize("NFKD", str(text or "").replace("'", ""))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", "".join(c for c in text if not unicodedata.combining(c)).casefold()).split())


def plan_reference(text):
    """One plan reference in the source's own spelling. Nothing else can reach the query."""
    found = PLAN.fullmatch(" ".join(text.upper().split()))
    if not found:
        raise InputError(f"{text!r} is not a survey plan reference. Give the kind and number, such as 'DP 414898', "
                         "'DPS 12345', 'SO 536085', 'LT 577035' or 'ML 1312/3'. An address or title number will not work.")
    return f"{found[1]} {found[2]}"


def predicate(plan):
    """Rows that may name the plan. match_kind() then keeps whole entries only.

    One loose test takes the server 2 seconds and six exact ones take 7, but for a short
    number the loose test would bring back thousands of other plans.
    """
    # Some rows have no plan list, only a description such as "Area B DP 25866".
    bare = f"(affected_surveys IS NULL AND appellation LIKE '%{plan}%')"
    if len(re.findall(r"\d+", plan)[0]) >= 5:
        return f"affected_surveys LIKE '%{plan}%' OR {bare}"
    tests = [f"affected_surveys = '{plan}'", f"affected_surveys LIKE '{plan}, %'",
             f"affected_surveys LIKE '%, {plan}'", f"affected_surveys LIKE '%, {plan}, %'", bare]
    if "/" not in plan:
        tests += [f"affected_surveys LIKE '{plan}/%'", f"affected_surveys LIKE '%, {plan}/%'"]
    return " OR ".join(tests)


def match_kind(plan, surveys, appellation):
    if plan in surveys:
        return "listed"
    if any(s.startswith(plan + "/") for s in surveys):
        return "listed part"
    part = r"(?:/[A-Z0-9]{1,3})?" if "/" not in plan else ""
    if not surveys and re.search(rf"\b{re.escape(plan)}{part}(?![\w/])", appellation or ""):
        return "description only"
    return None


def fetch(url):
    data = nzfetch.fetch_json(url, timeout=40, allowed_hosts={HOST}, max_bytes=8_000_000)
    return data[0] if isinstance(data, tuple) else data


def query_url(layer, where, **more):
    return f"{SERVICE}/{layer}/query?" + urlencode({"where": where, "returnGeometry": "false", "f": "json"} | more)


def ask(url):
    data = fetch(url)
    if isinstance(data, dict) and "error" in data:
        problem = data["error"] if isinstance(data["error"], dict) else {}
        raise nzfetch.FetchError(f"the map service refused the query: {problem.get('code')} {problem.get('message')}")
    if not isinstance(data, dict):
        raise ValueError("answer is not a JSON object")
    return data


def number(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("not a number")
    return value


def record(raw, layer, plan):
    a = raw["attributes"]
    if type(a["id"]) is not int or not isinstance(a["parcel_intent"], str) or not isinstance(a["land_district"], str):
        raise ValueError("parcel fields missing")
    surveys = [s.strip() for s in (a["affected_surveys"] or "").split(",") if s.strip()]
    kind = match_kind(plan, surveys, a["appellation"])
    if kind is None:
        return None  # another plan whose number contains this one
    line = layer == LINES
    length = number(a.get("SHAPE_Length")) if line else None
    return {
        "parcel_id": a["id"],
        "appellation": a["appellation"],
        "type": a["parcel_intent"],
        "shape": "line" if line else "area",
        "land_district": a["land_district"],
        "plans": surveys,
        "plan_match": kind,
        "titles": [t.strip() for t in (a.get("titles") or "").split(",") if t.strip()],
        "statutory_actions": [t.strip() for t in re.split(r"[\r\n]+", a.get("statutory_actions") or "") if t.strip()],
        "survey_area_m2": number(a.get("survey_area")),
        "calculated_area_m2": number(a.get("calc_area")),
        "mapped_length_m": round(length, 1) if length is not None else None,
    }


def read_layer(layer, plan):
    """The plan's rows, the names of unreadable ones, and whether any were left unread."""
    rows, skipped, seen, offset = [], [], set(), 0
    while True:
        data = ask(query_url(layer, predicate(plan), outFields=FIELDS, orderByFields="OBJECTID",
                             resultOffset=offset, resultRecordCount=PAGE))
        page = data.get("features")
        if not isinstance(page, list):
            raise ValueError("feature list missing")
        for raw in page:
            try:
                key = raw["attributes"]["OBJECTID"]
                if key not in seen:
                    seen.add(key)
                    row = record(raw, layer, plan)
                    if row:
                        rows.append(row)
            except (KeyError, TypeError, ValueError, AttributeError):
                a = raw.get("attributes") if isinstance(raw, dict) else None
                skipped.append(str(a.get("appellation") or a.get("id")) if isinstance(a, dict) else "unnamed record")
        offset += len(page)
        more = data.get("exceededTransferLimit") is True or len(page) >= PAGE
        if not page and more:
            raise ValueError("the service claims more records but returned an empty page")
        if not more or not page or offset >= MAX_ROWS:
            break
        time.sleep(PAUSE)
    if skipped and not rows:
        raise ValueError(f"none of {len(skipped)} matching records could be read")
    return rows, skipped, more


def newest_title():
    """The service gives no refresh date. The newest title it holds shows roughly how old the copy is."""
    data = ask(query_url(TITLES, "issue_date IS NOT NULL", outFields="issue_date", orderByFields="issue_date DESC", resultRecordCount=1))
    value = data["features"][0]["attributes"]["issue_date"]
    if type(value) is not int:
        raise ValueError("title date is not a number")
    # LINZ dates are NZ midnight or office hours held as UTC; the calendar date needs no more than this.
    return (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=value)).date().isoformat()


def natural(row):
    """Area Z before Area AA, and Area A before Marked A."""
    return [(len(word), word) for word in (row["appellation"] or "").split()]


def choose(value, options, kind):
    if value is None:
        return None
    found = [o for o in options if plain(o) == plain(value)] or [o for o in options if plain(value) and plain(value) in plain(o)]
    if not found:
        raise InputError(f"Unknown {kind} {value!r}. Choose from: {', '.join(options)}")
    return found


def tally(rows, key):
    out = {}
    for row in rows:
        out[row[key]] = out.get(row[key], 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


def plan(args):
    ref = plan_reference(args.plan)
    districts = choose(args.district, DISTRICTS, "land district")
    choose(args.type, TYPES, "type")
    rows, skipped, unread = [], [], False
    for layer in (AREAS, LINES):
        got, bad, more = read_layer(layer, ref)
        rows, skipped, unread = rows + got, skipped + bad, unread or more
        time.sleep(PAUSE)
    meta = provenance(query_url(AREAS, predicate(ref), outFields="*"), OWNER, licence="CC BY 4.0")
    meta["source_urls"] = [query_url(layer, predicate(ref), outFields="*") for layer in (AREAS, LINES)]
    meta["attribution"] = "Outdoor Access Commission; Toitū Te Whenua Land Information New Zealand"
    meta["plan"] = ref
    lots = []
    if not rows:
        lots, bad, more = read_layer(PRIMARY, ref)
        skipped.extend(bad)
        unread = unread or more
        if not lots and unread:
            raise ValueError("incomplete search cannot establish whether the plan exists")
        if not lots:
            raise InputError(f"{ref} is not in this service, on any lot, easement or covenant. Check the kind (DP, DPS, SO, LT, ML) "
                             "and number. The copy is refreshed monthly, so a very recent plan may be missing.")
    try:
        meta["newest_title_in_service"] = newest_title()
    except (nzfetch.FetchError, ValueError, KeyError, IndexError, TypeError, OverflowError):
        meta["newest_title_in_service"] = None
    found = [r for r in rows if (not districts or r["land_district"] in districts)]
    by_district = tally(rows or lots, "land_district")
    if args.type:
        wanted = choose(args.type, TYPES, "type")
        found = [r for r in found if r["type"] in wanted]
    found.sort(key=lambda r: (r["land_district"], r["type"], natural(r)))
    shown = found[:args.limit]
    notices = ["This copy may be out of date."]
    selected = [r for r in lots if not districts or r["land_district"] in districts]
    if lots and not selected:
        notices.append(f"No lots found for {ref} in the requested district. Check the district and plan number.")
    elif lots and unread:
        notices.append(f"{ref} appears on primary parcels, but the search is incomplete.")
    elif lots:
        notices.append(f"{ref} is on {len(selected)} lots or other primary parcels in this service, with no easement, covenant or other "
                       "non-primary parcel recorded. Interests that are not drawn on a plan would not appear.")
    elif not found:
        notices.append(f"{ref} has {len(rows)} records, but none match the filters.")
    if len(by_district) > 1:
        notices.append(f"More than one plan is numbered {ref}: older numbers were reused in each land district "
                       f"({', '.join(by_district)})." + (" Use --district to choose one." if rows else ""))
    notices.append("Recorded on the same plan does not mean that a parcel burdens or benefits a particular lot. Check the title and instrument.")
    meta |= {"matched": len(found), "returned": len(shown), "by_type": tally(found, "type"), "by_land_district": by_district,
             "skipped": skipped, "more_not_read": unread, "partial": bool(skipped or unread or len(shown) < len(found)),
             "update_frequency": "monthly, refresh date not published", "notice": " ".join(notices)}
    return result_envelope(shown, meta)


def limit(text):
    if not text.isdigit() or not 1 <= int(text) <= 2000:
        raise argparse.ArgumentTypeError("must be a whole number from 1 to 2000")
    return int(text)


def build_parser():
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("plan", help="non-primary parcels recorded on one plan", allow_abbrev=False)
    one.add_argument("plan", help="plan reference, such as 'DP 414898'")
    one.add_argument("--type", help="such as easement, covenant, lease or esplanade strip")
    one.add_argument("--district", help="land district, for an old number used in several")
    one.add_argument("--limit", type=limit, default=100)
    one.add_argument("--json", action="store_true")
    return parser


def run(argv):
    info = provenance(SERVICE, OWNER, licence="CC BY 4.0")
    try:
        return plan(build_parser().parse_args(argv))
    except InputError as exc:
        return error_envelope(2, str(exc), info)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}", info, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Survey plan data could not be read: {exc}", info)


def size(row):
    if row["shape"] == "line":
        return "line, no area" + (f", {row['mapped_length_m']:g} m mapped" if row["mapped_length_m"] is not None else "")
    parts = [f"{row[k]:g} m² {label}" for k, label in (("survey_area_m2", "surveyed"), ("calculated_area_m2", "calculated")) if row[k] is not None]
    return ", ".join(parts) or "no area published"


def show(result):
    meta = result["meta"]
    print(f"{OWNER} | {SERVICE} | retrieved {meta['retrieved_at']}")
    print(f"{meta['plan']}: {meta['returned']} of {meta['matched']} records shown "
          f"({', '.join(f'{n} {t}' for t, n in meta['by_type'].items()) or 'none'})")
    print(f"Monthly copy of LINZ data, refresh date not published. Newest title in it: {meta['newest_title_in_service'] or 'not read'}")
    if meta["skipped"] or meta["more_not_read"]:
        print(f"Partial: could not read {', '.join(meta['skipped']) or 'none'}"
              + ("; the plan has more records than were read" if meta["more_not_read"] else ""))
    print(meta["notice"])
    for row in result["results"]:
        print(f"\n{row['appellation'] or 'no description'} | {row['type']} | {row['land_district']} | {size(row)}")
        print(f"  parcel {row['parcel_id']} | plans: {', '.join(row['plans']) or 'none listed'}"
              + (f" | matched on {row['plan_match']}" if row["plan_match"] != "listed" else "")
              + (f" | titles: {', '.join(row['titles'])}" if row["titles"] else ""))
        for action in row["statutory_actions"]:
            print(f"  {action}")


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        show(result)
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
