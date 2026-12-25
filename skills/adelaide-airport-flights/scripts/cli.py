#!/usr/bin/env python3
"""Read one dated domestic or international Adelaide Airport board."""
import html
import unicodedata
import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "adelaideairport.com.au"
SOURCE = "https://" + HOST + "/flight-information/"
OWNER = "Adelaide Airport Ltd (AAL)"
LICENCE = "© AAL. Acknowledge AAL. Commercial use requires prior written consent. https://adelaideairport.com.au/terms/copyright/"
DAYS = {"yesterday": -1, "today": 0, "tomorrow": 1}
NOTE = ("Board clock times assumed Australia/Adelaide (ACST or ACDT). Estimates are not actual times. "
        "Blank fields, update time and coverage beyond the returned board are unknown. "
        "Status and gates may change. Check with the airline.")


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


def string(record, key, optional=False):
    v = record[key]
    if v is None and optional:
        return None
    if not isinstance(v, str) or "\ufffd" in v or (not optional and not v.strip()):
        raise ValueError(f"Invalid {key}")
    return v.strip() or None


def timestamp(raw):
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", raw):
        raise ValueError("Unexpected airport clock format")
    return datetime.fromisoformat(raw)


def parse(items, direction, kind, day):
    if not isinstance(items, list):
        raise ValueError("Missing or invalid flight board")
    if not items:
        raise ValueError("The board has no flights and does not say why. Confirm with the airline")
    rows, seen = [], set()
    city, home = ("from", "to") if direction == "A" else ("to", "from")
    for item in items:
        if (not isinstance(item, dict) or item["direction"] != direction or item["flightType"] != kind
                or item[home + "Code"] != "ADL"):
            raise ValueError("Wrong flight board")
        if item["date"] != day.isoformat() + "T00:00:00":
            raise ValueError("Stale or mismatched board date")
        scheduled = timestamp(string(item, "scheduledDate"))
        if scheduled.date() != day:
            raise ValueError("Wrong scheduled date")
        estimate = string(item, "estimatedDate", True)
        if estimate == "0001-01-01T00:00:00":
            estimate = None
        if estimate and abs(timestamp(estimate) - scheduled) > timedelta(days=2):
            raise ValueError("Check estimate date")
        number = string(item, "flightNumberWithAirlineCode")
        if number != string(item, "airlineCode") + string(item, "flightNumber"):
            raise ValueError("Check flight number")
        code = string(item, city + "Code")
        if not re.fullmatch("[A-Z]{3}", code):
            raise ValueError("Unexpected airport code")
        key = (number, scheduled, code)
        if key in seen:
            raise ValueError("Duplicate board entry")
        seen.add(key)
        rows.append(dict(flight=number, airline=string(item, "airlineName"),
                         city=string(item, city + "Name"), airport=code,
                         via=string(item, city + "Name2", True),
                         scheduled=scheduled.isoformat(), estimated=estimate,
                         gate=string(item, "gateNumber", True), status_label=string(item, "status1", True)))
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("direction", choices=["arrivals", "departures"], metavar="direction", help="arrivals or departures")
    parser.add_argument("kind", choices=["domestic", "international"], metavar="kind", help="domestic or international")
    parser.add_argument("--day", choices=DAYS, default="today")
    filters = parser.add_mutually_exclusive_group()
    filters.add_argument("--flight", help="Exact airline code and flight number")
    filters.add_argument("--city", help="Exact other endpoint city or airport code")
    parser.add_argument("--json", action="store_true")
    url = SOURCE

    def metadata():
        return provenance(url, OWNER, licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        flight = "".join((args.flight or "").upper().split())
        city = plain(args.city)
        if args.flight is not None and not flight or args.city is not None and not city:
            raise InputError("Supply a non-blank flight or city")
        direction, kind = args.direction[0].upper(), args.kind[0].upper()
        url = (f"https://{HOST}/api/flight-information/filtered-flights?direction={direction}"
               f"&flightType={kind}&city=&airline=&timeframe={args.day}&searchTerms=")
        local = ZoneInfo("Australia/Adelaide")
        items = empty_page.no_error(nzfetch.fetch_json(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000, same_page=True))
        day = datetime.now(local).date() + timedelta(days=DAYS[args.day])
        rows = parse(items, direction, kind, day)
        matches = [r for r in rows if (not flight or r["flight"].upper() == flight)
                   and (not city or city == plain(r["city"])
                        or args.city.strip().casefold() == r["airport"].casefold())]
        meta = metadata()
        meta.update(board_url=SOURCE, direction=args.direction, kind=args.kind, latest_data=day.isoformat(),
                    latest_data_kind="board date", timezone_assumed=local.key, note=NOTE,
                    total=len(rows), matched=len(matches), paging_complete=True, upstream_total=None)
        if not matches:
            return error_envelope(2, "No match on the selected board", meta)
        return result_envelope(matches, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), metadata())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), metadata(),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Adelaide time zone data required", metadata())
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Check Adelaide Airport board: {exc}", metadata())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print(meta["latest_data"], meta["kind"], meta["direction"], meta["matched"], "of", meta["total"],
              "returned rows, single response")
        print(meta["note"])
        for row in data["results"]:
            print(row["flight"], row["airline"], row["city"], row["airport"],
                  "via " + row["via"] if row["via"] else "")
            print("Scheduled", row["scheduled"], "estimated", row["estimated"] or "unknown",
                  "gate", row["gate"] or "unknown", "status", row["status_label"] or "unknown")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
