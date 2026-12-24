#!/usr/bin/env python3
"""Read weekly rules and individual dates from selected Australian council bin calendars."""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

PROVIDER = "https://loopedincouncils.com/waste-collection-calendar/"
COUNCILS = {
    "ku-ring-gai": ("Ku-ring-gai Council", "Australia/Sydney", "ku-ring-gai"),
    "qprc": ("Queanbeyan-Palerang Regional Council", "Australia/Sydney", "qprc"),
    "redland": ("Redland City Council", "Australia/Brisbane", "redland"),
    "south-burnett": ("South Burnett Regional Council", "Australia/Brisbane", "sbrc"),
}
WEEK = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
NOTICE = ("Calendar entries only. Weekly rules are separate from individual dates. "
          "No publication timestamp. Service eligibility, actual collections and changes unknown. "
          "Check the council calendar for exceptions and special events.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv, args):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--council", required=True, choices=COUNCILS)
    p.add_argument("--address", required=True, help="exact number, street with type and suburb, no postcode")
    p.add_argument("--month", help="YYYY-MM this calendar year or next, default current local month")
    p.add_argument("--json", action="store_true")
    p.parse_args(argv, namespace=args)
    args.address = " ".join(args.address.replace(",", " ").split())
    if not re.fullmatch(r"[0-9][0-9A-Za-z /.'-]{5,139}", args.address) or len(args.address.split()) < 4:
        p.error("include number, street, full street type and suburb")
    now = datetime.now(ZoneInfo(COUNCILS[args.council][1]))
    if args.month is None:
        args.month = now.strftime("%Y-%m")
    if (not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month)
            or int(args.month[:4]) not in (now.year, now.year + 1)):
        p.error("use YYYY-MM in the current or following local year")


def matches(address, value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("invalid address field")
    return " ".join(value.replace(",", " ").split()).casefold() == address.casefold()


def fetch(council, path, params):
    host = council + ".waste-info.com.au"
    url = f"https://{host}/api/v1/{path}.json?" + urlencode(params)
    return nzfetch.fetch_json(url, allowed_hosts=[host], timeout=15, max_bytes=500000)


def find_property(council, address):
    rows = fetch(council, "property_search", {"query[address_i_cont]": address})
    if not isinstance(rows, list):
        raise ValueError("unexpected address response")
    ids = [row["id"] for row in rows if matches(address, row["address"])]
    if not ids:
        raise InvalidInput("no exact address returned, check council spelling, number, street type and suburb")
    if len(ids) != 1:
        raise InvalidInput("ambiguous address, check the council calendar")
    if type(ids[0]) is not int or ids[0] <= 0:
        raise ValueError("invalid property reference")
    return ids[0]


def calendar(data, args):
    prop, events = data["property"], data["events"]
    if not matches(args.address, prop["address"]) or not isinstance(events, list):
        raise ValueError("mismatched address or calendar")
    service = prop["service_type"]
    if service not in ("all_collections", "no_organics"):
        raise ValueError("no verified regular collection service")
    year = int(args.month[:4])
    first, last = date(year, 1, 1), date(year, 12, 31)
    weekly, dated = {}, {}
    skipped = 0
    for event in events:
        kind = event["event_type"]
        if kind == "special":
            skipped += 1
            continue
        if kind not in ("waste", "organic", "recycle", "paper"):
            raise ValueError("unrecognised bin type")
        if "end" in event or "end_date" in event:
            raise ValueError("unexpected limited collection period")
        if "daysOfWeek" in event:
            day, = event["daysOfWeek"]
            anchor = date.fromisoformat(event["start_date"])
            if (type(day) is not int or day != anchor.isoweekday() % 7 or event["dow"] != [day]
                    or not -7 <= (anchor - first).days <= 6 or "start" in event or kind in weekly):
                raise ValueError("invalid weekly rule")
            weekly[kind] = dict(bin=kind, weekday=WEEK[day], rule_start=anchor.isoformat())
        else:
            start = date.fromisoformat(event["start"])
            if "dow" in event or "start_date" in event or not first - timedelta(days=14) <= start <= last + timedelta(days=14):
                raise ValueError("unexpected dated collection")
            dated.setdefault(kind, []).append(start)
    expected = {"waste", "recycle"}
    if service == "all_collections":
        expected.add("organic")
    if args.council == "ku-ring-gai":
        expected.add("paper")
    if set(weekly) & set(dated) or set(weekly) | set(dated) != expected:
        raise ValueError("missing or conflicting calendar series")
    rows = list(weekly.values())
    for kind, days in dated.items():
        days.sort()
        if (days[0] > first + timedelta(days=13) or days[-1] < last - timedelta(days=13)
                or any((b - a).days != 14 for a, b in zip(days, days[1:]))):
            raise ValueError("incomplete or irregular dated series, check the council calendar")
        selected = [d.isoformat() for d in days if d.isoformat()[:7] == args.month]
        if not selected:
            raise ValueError("no verified dates for month")
        rows.append(dict(bin=kind, dates=selected))
    return rows, service, skipped


def lookup(args, meta):
    pid = find_property(args.council, args.address)
    year = args.month[:4]
    data = fetch(args.council, f"properties/{pid}",
                 dict(start=year + "-01-01", end=year + "-12-31", new_layout="true"))
    rows, service, skipped = calendar(data, args)
    meta.update(total=len(rows), paging_complete=True, service_type=service, month=args.month,
                timezone=COUNCILS[args.council][1], annual_special_events_excluded=skipped,
                latest_data=None, warning=NOTICE)
    return result_envelope(rows, meta)


def source(args):
    if args.council not in COUNCILS:
        return provenance(PROVIDER, "LoopedIn Councils")
    owner, _, slug = COUNCILS[args.council]
    url = f"https://apps.impactapps.com.au/{slug}/calendar"
    return provenance(url, owner + " via LoopedIn Councils", licence="No open licence found")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    args = argparse.Namespace(council=None)
    try:
        arguments(argv, args)
        result = lookup(args, source(args))
    except (InvalidInput, nzfetch.FetchError, KeyError, ValueError, TypeError, AttributeError) as exc:
        code = 6
        message = "Cannot verify address or complete calendar. Check council website."
        if isinstance(exc, InvalidInput):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.Blocked):
            code, message = 4, "network error: calendar service blocked or rate limited"
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code, message = 5, "network error: calendar service unavailable"
        result = error_envelope(code, message, source(args), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**meta))
        print("{month} | {timezone} | {service_type} | all {total} bin series".format(**meta))
        print(NOTICE)
        for row in result["results"]:
            if "weekday" in row:
                print("{bin}: weekly {weekday}, rule starts {rule_start}".format(**row))
            else:
                print(row["bin"], *row["dates"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
