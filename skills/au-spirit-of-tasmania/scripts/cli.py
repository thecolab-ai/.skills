#!/usr/bin/env python3
"""Read Spirit of Tasmania sailing times in both directions."""
import argparse
import html
import json
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.spiritoftasmania.com.au/wp-json/sot/v1/sailings?route=both&days=14"
OWNER = "TT-Line Company Pty Ltd"
ROUTES = {"geelong-to-devonport": ("Geelong", "Devonport"), "devonport-to-geelong": ("Devonport", "Geelong")}
PORTS = {"Geelong": "GEX", "Devonport": "DPO"}
TIMES = ("scheduled_depart", "scheduled_arrive", "estimated_depart", "estimated_arrive", "checkin_start", "checkin_end")
NOTICE = ("Port local times (AEST or AEDT). Missing times unknown. Guide only, subject to change. "
          "The board can include departures already past.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def port(value):
    key = plain(value).replace(" ", "")
    for name, code in PORTS.items():
        if key in (name.casefold(), code.casefold()):
            return name
    raise argparse.ArgumentTypeError("Use Geelong (GEX) or Devonport (DPO)")


def departure_date(value):
    return date.fromisoformat(re.sub(r"[\u2010-\u2015\u2212]", "-", value.strip()))


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def request_key(url):
    parts = urlsplit(url)
    return (parts.scheme, parts.netloc.lower(), parts.path.removesuffix("/"),
            sorted(parse_qsl(parts.query, keep_blank_values=True)))


def fetch_json(url):
    body, _, final = nzfetch.fetch_bytes(
        url, accept="application/json,*/*", expect_json=True,
        timeout=12, allowed_hosts={"www.spiritoftasmania.com.au"}, max_bytes=200_000)
    if request_key(final) != request_key(url):
        raise ValueError("Redirect changed the API endpoint or query")
    return json.loads(body.decode("utf-8"))


def parse_slot(slot, day, origin, destination, period):
    if not isinstance(slot, dict):
        raise ValueError("Invalid sailing")
    times = {}
    for key in TIMES:
        value = slot[key]
        if value is not None or key.startswith("scheduled"):
            value = datetime.strptime(value, "%Y-%m-%dT%H:%M:%S").isoformat()
        times[key] = value
    if times["scheduled_depart"][:10] != day or times["scheduled_depart"] >= times["scheduled_arrive"]:
        raise ValueError("Inconsistent scheduled times")
    if times["checkin_start"] and times["checkin_end"] and times["checkin_start"] > times["checkin_end"]:
        raise ValueError("Reversed check-in window")
    flags = {key: slot[key] for key in ("cancelled", "depart_delayed", "arrive_delayed")}
    label = slot["status_label"]
    if (any(type(flag) is not bool for flag in flags.values()) or not isinstance(label, str)
            or not label.strip() or not label.isprintable()):
        raise ValueError("Invalid sailing status")
    return dict(origin=origin, destination=destination, origin_code=PORTS[origin], destination_code=PORTS[destination],
                period=period, status_label=label, **times, **flags)


def parse_feed(feed, now):
    if not isinstance(feed, dict) or set(feed) != {"generated_at", "ttl_seconds", "from_unix", "to_unix", "directions"}:
        raise ValueError("Unexpected or paginated feed")
    generated = datetime.fromisoformat(feed["generated_at"])
    first = datetime.fromtimestamp(feed["from_unix"], timezone.utc)
    if (feed["ttl_seconds"] != 300 or (now - generated).total_seconds() < -60
            or first.date() not in {generated.date(), generated.date() + timedelta(days=1)}
            or first.time().isoformat() != "00:00:00" or feed["to_unix"] - feed["from_unix"] != 14*86400):
        raise ValueError("Unexpected sailing window")
    routes = feed["directions"]
    if not isinstance(routes, dict) or set(routes) != set(ROUTES):
        raise ValueError("Missing or unexpected route")
    rows, skipped = [], []
    for route, (origin, destination) in ROUTES.items():
        d = routes[route]
        if (not isinstance(d, dict) or set(d) != {"departs_from", "travels_to", "departs_from_code", "travels_to_code", "sailings"}
                or (d["departs_from"], d["travels_to"]) != (origin, destination)
                or (d["departs_from_code"], d["travels_to_code"]) != (PORTS[origin], PORTS[destination])
                or not isinstance(d["sailings"], list) or len(d["sailings"]) != 14):
            raise ValueError("Incomplete sailing calendar")
        for i, record in enumerate(d["sailings"]):
            day = first + timedelta(days=i)
            if isinstance(record, dict) and set(record) - {"id", "date", "date_unix", "day", "night"}:
                raise ValueError("Unexpected calendar fields")
            if (not isinstance(record, dict) or record.get("date") != day.date().isoformat()
                    or record.get("date_unix") != day.timestamp()):
                # Keep the index aligned. Never assign a sailing to a guessed date.
                skipped.extend((origin, day.date(), p) for p in ("day", "night"))
                continue
            for period in ("day", "night"):
                try:
                    slot = record[period]
                    # A second record for this date can contradict even an explicit null.
                    if any(isinstance(other, dict) and other.get("date") == record["date"]
                           and (period not in other or other[period] != slot) for other in d["sailings"]):
                        raise ValueError("Conflicting slots for the same date")
                    if slot is not None:
                        rows.append(parse_slot(slot, record["date"], origin, destination, period))
                except (KeyError, ValueError, TypeError):
                    skipped.append((origin, day.date(), period))
    return first.date(), sorted(rows, key=lambda row: row["scheduled_depart"]), skipped


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--from", dest="origin", type=port, help="Geelong (GEX) or Devonport (DPO)")
    parser.add_argument("--period", type=plain, choices=("day", "night"))
    parser.add_argument("--date", type=departure_date, help="local scheduled departure date YYYY-MM-DD")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    feed = fetch_json(URL)
    now = datetime.now(timezone.utc)
    first, rows, unreadable = parse_feed(feed, now)
    last = first + timedelta(days=13)
    if args.date and not first <= args.date <= last:
        raise InputError(f"Date outside {first} to {last}. Service unknown.")
    skipped = [f"{port} {day} {period}" for port, day, period in unreadable]

    def matches(origin, day, period):
        return ((not args.origin or args.origin == origin) and (not args.date or args.date == day)
                and (not args.period or args.period == period))

    filtered = [r for r in rows if matches(r["origin"], date.fromisoformat(r["scheduled_depart"][:10]), r["period"])]
    if not filtered and any(matches(*item) for item in unreadable):
        raise ValueError(f"Partial board, no verified match. Skipped {len(skipped)}: " + ", ".join(skipped))
    empty = [port for port in PORTS if (not args.origin or port == args.origin)
             and not any(r["origin"] == port for r in filtered)
             and not any(item[0] == port and matches(*item) for item in unreadable)]
    meta = provenance(URL, OWNER, latest_data=feed["generated_at"], retrieved_at=now.isoformat())
    meta.update(total=len(filtered), returned=len(filtered), paging_complete=True, warning=NOTICE,
                window_start=first.isoformat(), window_end=last.isoformat())
    if (now - datetime.fromisoformat(feed["generated_at"])).total_seconds() > feed["ttl_seconds"]:
        meta["warning"] = "Board older than 300 seconds. Current sailings unknown. " + NOTICE
    if empty:
        period = f" {args.period}" if args.period else ""
        day = f" on {args.date}" if args.date else ""
        meta["warning"] += f" No{period} sailings listed from {', '.join(empty)}{day}. Service unknown."
    if skipped:
        meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
        meta["warning"] += f" Partial board. Skipped {len(skipped)}: " + ", ".join(skipped)
    return result_envelope(filtered, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        payload = run(argv)
    except (OSError, ValueError, KeyError, TypeError, OverflowError, nzfetch.FetchError) as exc:
        code, message = 6, f"Unexpected Spirit sailing board: {exc}"
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        payload = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{OWNER} | {URL} | dated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"Feed window {meta['window_start']} to {meta['window_end']}")
        print(f"{meta['total']} matches in unpaged feed. {meta['warning']}")
        for row in payload["results"]:
            print(row["origin"], "to", row["destination"], row["period"], row["status_label"],
                  f"({row['origin_code']} to {row['destination_code']})")
            print("  " + " | ".join(f"{key} {row[key] or '–'}" for key in TIMES))
            print("  " + " | ".join(f"{key} {row[key]}" for key in ("cancelled", "depart_delayed", "arrive_delayed")))
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
