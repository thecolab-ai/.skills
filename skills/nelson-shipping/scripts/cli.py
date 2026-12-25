#!/usr/bin/env python3
"""Read one public Port Nelson shipping schedule tab."""
import argparse
import html
import re
import unicodedata
from datetime import datetime, timedelta
import json
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Port Nelson"
URL = "https://www.portnelson.co.nz/port-users/shipping-schedule/"
API = "https://www.portnelson.co.nz/Umbraco/api/ShippingSchedule/"
TABS = {"in-port": "inPort", "arriving": "arriving", "departed": "departed"}
SIZE = 100
NOTICE = ("Published list only. Last update unknown. Estimates can change or be overdue. "
          "Port local time assumed. No live positions. Do not use for navigation.")
LICENCE = "© Port Nelson Limited. Personal, non-commercial reference only. Retain attribution and notices."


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


def stamp(obj):
    parts = [obj[k] for k in ("year", "month", "date", "hour", "minute")]
    if not all(type(n) is int for n in parts):
        raise ValueError("Invalid date fields")
    dt = datetime(*parts)
    if dt.strftime("%a %H:%M %d/%m/%Y") != obj["text"]:
        raise ValueError("Port display date and numeric timestamp disagree")
    return dt


def vessel(raw, tab, now):
    arrival = stamp(raw["arrivalDate"])
    departure = stamp(raw["departedDate"])
    if departure < arrival:
        raise ValueError("Departure before arrival")
    if tab != "arriving" and arrival > now:
        raise ValueError("Future reported arrival")
    if tab == "departed" and departure > now:
        raise ValueError("Future reported departure")
    fields = {}
    for key, name in (("vesselName", "vessel"), ("berthCode", "berth"), ("purpose", "purpose"),
                      ("operatorCode", "operator"), ("imO_Number", "imo_as_listed")):
        v = raw[key]
        if not isinstance(v, str) or "\ufffd" in v:
            raise ValueError(f"Unverified {key}")
        fields[name] = v.strip() or None
    if not fields["vessel"]:
        raise ValueError("Unnamed vessel")
    fields.update(arrival=arrival.isoformat(timespec="minutes"), arrival_estimated=tab == "arriving",
                  departure=departure.isoformat(timespec="minutes"), departure_estimated=tab != "departed",
                  overdue_estimate=(tab == "arriving" and arrival < now) or (tab != "departed" and departure < now))
    return fields


def schedule(tab, query):
    endpoint = API + TABS[tab]
    rows = []
    seen = set()
    total = None
    for page in range(5):
        # The public schedule uses a JSON search body, with pages numbered from zero.
        criteria = dict(CurrentPage=page, Take=SIZE, Operator="All", SortAsc=True)
        data = empty_page.no_error(nzfetch.fetch_json(endpoint, data=json.dumps(criteria).encode(),
                                  headers={"Content-Type": "application/json"},
                                  allowed_hosts={"www.portnelson.co.nz"}, timeout=12, max_bytes=750000, same_page=True))
        if set(data) != {"totalCount", "vessels"}:
            raise ValueError("Changed shipping schedule reply")
        count = data["totalCount"]
        batch = data["vessels"]
        if type(count) is not int or count < 0 or (total is not None and count != total):
            raise ValueError("Missing or changing schedule total")
        total = count
        if not isinstance(batch, list) or len(batch) != min(SIZE, total - len(rows)):
            raise ValueError("Truncated shipping schedule")
        now = nztime.now().replace(tzinfo=None, second=0, microsecond=0)
        for raw in batch:
            row = vessel(raw, tab, now)
            key = row["vessel"], row["berth"], row["arrival"], row["departure"]
            if key in seen:
                raise ValueError("Repeated port call or page")
            seen.add(key)
            rows.append(row)
        if len(rows) == total:
            break
    else:
        raise ValueError("Schedule exceeds five pages")
    matches = [r for r in rows if plain(query) in plain(r["vessel"])]
    if rows and not matches:
        raise InputError("No matching vessel in the selected list")
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(source_endpoint=endpoint, tab=tab, updated_at=None, timezone="Pacific/Auckland",
                total=total, returned=len(matches), pages=page + 1, paging_complete=True, warning=NOTICE)
    if not rows:
        meta["warning"] += " No vessels listed. Check with the port for current movements."
    if tab == "departed" and any(datetime.fromisoformat(r["departure"]).date() < now.date() - timedelta(days=30)
                                 for r in matches):
        meta["warning"] += " The port lists departures older than 30 days."
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("tab", choices=TABS)
    parser.add_argument("--vessel", help="case-insensitive substring")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.vessel is not None and not plain(args.vessel):
            raise InputError("Use a nonblank vessel name")
        data = schedule(args.tab, (args.vessel or "").strip())
    except (ValueError, TypeError, KeyError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify schedule: {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(LICENCE, URL, "retrieved", meta["retrieved_at"])
        print(args.tab, meta["returned"], "of", meta["total"], "Pacific/Auckland |", meta["warning"])
        for r in data["results"]:
            print(r["vessel"], r["berth"] or "unknown berth", r["purpose"] or "unknown purpose",
                  r["operator"] or "unknown operator", "IMO field " + (r["imo_as_listed"] or "unknown"),
                  ("ETA " if r["arrival_estimated"] else "Arrived ") + r["arrival"],
                  ("ETD " if r["departure_estimated"] else "Departed ") + r["departure"],
                  "overdue estimate" if r["overdue_estimate"] else "", sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
