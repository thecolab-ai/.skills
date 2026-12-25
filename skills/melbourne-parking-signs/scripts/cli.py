#!/usr/bin/env python3
"""Read Melbourne parking zone inventories by zone ID or street name."""
import html
import unicodedata
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "City of Melbourne"
HOST = "data.melbourne.vic.gov.au"
API = f"https://{HOST}/api/explore/v2.1/catalog/datasets"
SIGNS = "sign-plates-located-in-each-parking-zone"
STREETS = "parking-zones-linked-to-street-segments"
URL = f"https://{HOST}/explore/dataset/{SIGNS}/"
STREET_URL = f"https://{HOST}/explore/dataset/{STREETS}/"
NOTICE = ("Dated inventories only. Times are local to Australia/Melbourne. Signs are linked by zone, "
          "not by bay. Missing records mean unknown. Current restrictions and permission unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--zone", type=int, help="numeric parking zone")
    group.add_argument("--street", help="full street name including suffix")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if args.zone is not None and args.zone <= 0 or args.street is not None and not plain(args.street):
        p.error("expected a positive zone number or street name")
    return args


def get(path, **params):
    data = empty_page.no_error(nzfetch.fetch_json(API + path + "?" + urlencode(params), allowed_hosts=[HOST],
                              timeout=20, max_bytes=1_000_000, same_page=True))
    if isinstance(data, dict) and ("error" in data or "error_code" in data):
        raise ValueError("the source reported an error")
    return data


def sources(now):
    data = get("", where=f'dataset_id in ("{STREETS}","{SIGNS}")', limit=2)
    if data["total_count"] != 2 or len(data["results"]) != 2:
        raise ValueError("expected both inventories")
    info = {r["dataset_id"]: r["metas"]["default"] for r in data["results"]}
    datasets, dates = {}, {}
    for key in (STREETS, SIGNS):
        dates[key] = info[key]["data_processed"]
        stamp = datetime.fromisoformat(dates[key])
        if stamp > now:
            raise ValueError(f"{key} future-dated")
        count = info[key]["records_count"]
        rows = get(f"/{key}/exports/json", limit=-1)
        if type(count) is not int or count < 0 or not isinstance(rows, list) or len(rows) != count:
            raise ValueError(f"empty or incomplete {key}")
        datasets[key] = rows
    return datasets, dates


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("missing inventory text")
    return value.strip()


def zone(row):
    number = row["parkingzone"]
    if type(number) is not int or number < 1:
        raise ValueError("invalid zone")
    return number


def lookup(data, args):
    segments, signs = {}, {}
    for row in data[STREETS]:
        if type(row["segment_id"]) is not int:
            raise ValueError("unexpected segment ID")
        item = dict(street=text(row["onstreet"]), start=text(row["streetfrom"]),
                    end=text(row["streetto"]) if row["streetto"] is not None else None,
                    segment_id=row["segment_id"])
        segments.setdefault(zone(row), []).append(item)
    for row in data[SIGNS]:
        start, end = row["time_restrictions_start"], row["time_restrictions_finish"]
        if not all(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d", t) for t in (start, end)):
            raise ValueError("changed sign time")
        item = dict(display=text(row["restriction_display"]), days=text(row["restriction_days"]),
                    start=start, end=end)
        signs.setdefault(zone(row), []).append(item)
    results = []
    for number in sorted(segments.keys() | signs.keys()):
        if args.zone and args.zone != number:
            continue
        if args.street and not any(plain(s["street"]) == plain(args.street)
                                   for s in segments.get(number, [])):
            continue
        results.append(dict(zone=number, street_segments=segments.get(number), sign_plates=signs.get(number)))
    if not results and (segments if args.street else segments or signs):
        raise InvalidInput("no recorded zone matched, check zone ID or full street name")
    return results


def display(rows, meta):
    print(f"{OWNER} | all {len(rows)} matching zones | retrieved {meta['retrieved_at']}\n{meta['warning']}")
    print(f"Signs processed {meta['signs_processed']} | {URL}")
    print(f"Streets processed {meta['streets_processed']} | {STREET_URL}")
    for row in rows:
        print("Zone", row["zone"])
        if not row["street_segments"]:
            print("  Street segments unknown")
        for s in row["street_segments"] or []:
            print(f"  {s['street']} | {s['start']} to {s['end'] or 'unknown'} | segment {s['segment_id']}")
        if not row["sign_plates"]:
            print("  Sign plates unknown")
        for s in row["sign_plates"] or []:
            print(f"  {s['display']} | {s['days']} {s['start']}–{s['end']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = arguments(argv)
        now = datetime.now(timezone.utc)
        data, dates = sources(now)
        rows = lookup(data, args)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid parking inventory: "}
        message = prefix.get(code, "") + str(exc)
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=max(dates.values(), key=datetime.fromisoformat))
    meta.update(street_source_url=STREET_URL, signs_processed=dates[SIGNS], streets_processed=dates[STREETS],
                sign_rows=len(data[SIGNS]), segment_rows=len(data[STREETS]), timezone="Australia/Melbourne",
                total_count=len(rows), returned=len(rows), paging_finished=True, warning=NOTICE)
    if not data[SIGNS]:
        meta["warning"] += " No sign plates listed. Parking rules are unknown."
    if not data[STREETS]:
        meta["warning"] += " No street segments listed. Zone boundaries are unknown."
    for key, stamp in dates.items():
        if now - datetime.fromisoformat(stamp) > timedelta(days=365):
            meta["warning"] += f" The {key} inventory is over a year old."
    if args.json:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
