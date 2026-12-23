#!/usr/bin/env python3
"""Read SeaLink's standard Kangaroo Island ferry timetable."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "SeaLink Kangaroo Island"
URL = "https://www.sealink.com.au/kangaroo-island/timetable/"
FARES = "https://www.sealink.com.au/kangaroo-island/sealink-kangaroo-island-ferry-service-fares/"
PORTS = {"cape-jervis": ("Cape Jervis", "To Kangaroo Island"),
         "penneshaw": ("Penneshaw", "From Kangaroo Island")}
WARNING = ("Standard departures only. Service on specific dates and timetable end date unknown. "
           "The visitor fares page lists a Christmas Day exclusion alongside expired prices. "
           "Christmas service unconfirmed.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def parse(page, today):
    if "</html>" not in page or "\ufffd" in page or re.search(r"""rel=['"]next""", page, re.I):
        raise ValueError("Incomplete or paginated response")
    parts = page.split("Standard Timetable: Kangaroo Island Ferry Service (departing ")
    if len(parts) != 3 or page.count("<table") != 2 or page.count("</table>") != 2:
        raise ValueError("Missing or additional timetable")
    tables = {}
    dates = set()
    for part in parts[1:]:
        title, _, rest = part.partition("</span>")
        port, _, start = title.partition(") - from ")
        key = port.lower().replace(" ", "-")
        if key not in PORTS or key in tables or port != PORTS[key][0]:
            raise ValueError("Unexpected or duplicate departure port")
        dates.add(datetime.strptime(start, "%d %B %Y").date())
        table, after = rest.split("</table>")
        if not clean(after).startswith("*Meets the coach connection"):
            raise ValueError("Changed coach footnote")
        rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
        # There is no independent total. Pin both published table sizes.
        if len(rows) != 13 or table.count("<tr") != 13:
            raise ValueError("Changed number of departures")
        cells = [[clean(c) for c in re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", r, re.S)] for r in rows]
        if cells[:2] != [[PORTS[key][1], "BOOK NOW"], ["Time", "Frequency"]]:
            raise ValueError("Changed direction or headers")
        departures = []
        for label, frequency in cells[2:]:
            if frequency not in ("Daily", "Mon-Fri") or not re.fullmatch(r"\d{1,2}:\d\d [ap]m\*?", label):
                raise ValueError("Unknown departure time or frequency")
            time = datetime.strptime(label.rstrip("*"), "%I:%M %p").strftime("%H:%M")
            if departures and time <= departures[-1]["departure"]:
                raise ValueError("Duplicate or unordered departure")
            departures.append(dict(origin=port, direction=PORTS[key][1], departure=time,
                                   frequency=frequency, coach_marked=label.endswith("*")))
        tables[key] = departures
    effective, = dates
    if effective > today:
        raise ValueError("Timetable not yet effective")
    check_in, = re.findall(r"Please check-in a minimum ([1-9]\d*) minutes prior to departure\.", page)
    crossing, = re.findall(r"The ferry crossing is approximately ([1-9]\d*) minutes\.", page)
    return tables, effective.isoformat(), int(check_in), int(crossing)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("origin", choices=PORTS)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.sealink.com.au"}, timeout=14, max_bytes=500_000)
        now = datetime.now(timezone.utc)
        tables, start, lead, duration = parse(page, now.astimezone(ZoneInfo("Australia/Adelaide")).date())
    except (ValueError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify SeaLink timetable: {exc}"
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "Missing Australia/Adelaide time zone data"
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        payload = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    else:
        rows = tables[args.origin]
        meta = provenance(URL, OWNER, retrieved_at=now.isoformat(), latest_data=start)
        meta.update(total=len(rows), returned=len(rows), paging_complete=True, zone="Australia/Adelaide",
                    minimum_check_in_minutes=lead, approximate_crossing_minutes=duration,
                    warning=WARNING, exception_reference=FARES)
        payload = result_envelope(rows, meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | {URL} | from {start} | retrieved {meta['retrieved_at']}")
        print(f"All {len(rows)} standard departures from {rows[0]['origin']} (Australia/Adelaide)")
        print(f"Minimum check-in {lead} minutes before departure. Approximate crossing {duration} minutes.")
        print(WARNING, FARES)
        for r in rows:
            print(r["departure"], r["frequency"], "*Meets the coach connection" if r["coach_marked"] else "")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
