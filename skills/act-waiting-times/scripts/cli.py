#!/usr/bin/env python3
"""Read Canberra Health Services queue sizes and non-critical waiting times."""
import argparse
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

PAGE = "https://www.canberrahealthservices.act.gov.au/before%2C-during-and-after-your-care/coming-to-the-emergency-department/before-you-arrive/emergency-department-waiting-times"
URL = ("https://www.canberrahealthservices.act.gov.au/_designs/generic-modules/entitywaitingtimes/"
       "asset-listings/dynamic-wait-times-data-raw-asset-listing/_nocache"
       "?CommonSettingsPageId=1991288&CustomSettingsPageId=1991359")
OWNER = "Canberra Health Services"
LICENCE = "© Australian Capital Territory. CC BY 4.0 with exceptions. Selected and reformatted."
NOTICE = ("General guide for non-critical patients only. Critical and urgent patients have priority. "
          "Individual waits are unknown. In a life-threatening emergency call Triple Zero (000).")
MEASURES = {"ED": "Expected wait within which four in five non-critical patients are seen",
            "WIC": "Average wait for non-critical patients over the previous two hours"}
SITES = {"WIC": {"BELWIC", "TUGWIC", "GUNWIC", "WECWIC", "DICWIC"},
         "ED": {"CBRHOSED", "NORHOSED"}}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def one(page, pattern):
    found = re.findall(pattern, page, re.S)
    if len(found) != 1:
        raise ValueError("Missing or repeated waiting time section")
    return found[0].strip()


def facilities(page):
    table = one(page, r'<table id="tblEntities">.*?<tbody>(.*?)</tbody></table>')
    entries = {}
    for row in re.findall(r"<tr>(.*?)</tr>", table, re.S):
        cells = re.findall(r'<td headers="tblEntitiesr1c([0-9]+)">([^<]*)</td>', row)
        if [i for i, _ in cells] != list("1234567"):
            raise ValueError("Changed centre table")
        key, name, kind, start, end, closed, active = [unescape(s).strip() for _, s in cells]
        if active == "No" or kind == "HOSPITAL":
            continue
        if active != "Yes" or not name or key in entries or key not in SITES[kind]:
            raise ValueError("Unexpected active facility")
        if (closed or not start < end <= "24:00"
                or not all(re.fullmatch(r"[012]\d:[0-5]\d", t) for t in (start, end))):
            raise ValueError("Unrecognised daily schedule")
        entries[key] = (name, kind, start, end)
    if entries.keys() != SITES["ED"] | SITES["WIC"]:
        raise ValueError("Incomplete active centre list")
    return entries


def timestamp(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def reading(entry, now):
    updated = timestamp(entry["lastUpdated"])
    if updated.tzinfo is None or updated > now + timedelta(minutes=1):
        raise ValueError("Missing offset or future update")
    if now - updated > timedelta(minutes=15):
        return "stale", None, None
    waits = [w for w in entry["waitTimes"] if w["name"] == "Wait"]
    if len(waits) != 1:
        raise ValueError("Missing or duplicate Wait field")
    queue, duration = waits[0]["queue"], waits[0]["duration"]
    if queue in (None, "") or duration in (None, ""):
        return "unavailable", None, None
    if not re.fullmatch(r"[0-9]+", queue) or not re.fullmatch(r"[0-9]+:[0-5][0-9]", duration):
        raise ValueError("Invalid patient count or wait duration")
    return "reported", int(queue), duration


def parse(page, now):
    if one(page, r'<td id="otherSettingsIsMaintenanceModeActive"[^>]*>(.*?)</td>') != "No":
        raise ValueError("Waiting time service in maintenance or unknown state")
    if one(page, r'<div id="divAlertsJSON">(.*?)</div>') not in ("", "[]"):
        raise ValueError("Check the source for active service alerts")
    centres = facilities(page)
    data = json.loads(one(page, r'<div id="divEntitiesJSON">([^<]+)</div>'))
    if not isinstance(data, list) or not data:
        raise ValueError("No waiting time records")
    index = {x["id"]: x for x in data}
    if len(index) != len(data) or index.keys() - centres.keys():
        raise ValueError("Duplicate or unknown centre ID")
    local = now.astimezone(ZoneInfo("Australia/Sydney")).strftime("%H:%M")
    rows = []
    for key, (name, kind, start, end) in centres.items():
        state, queue, duration, stamp = "outside published hours", None, None, None
        if start <= local < end:
            if key not in index:
                state = "unavailable"
            else:
                item = index[key]
                if (item["name"], item["type"]) != (name, kind):
                    raise ValueError("Centre identity mismatch")
                state, queue, duration = reading(item, now)
                stamp = item["lastUpdated"]
        rows.append(dict(facility=name, service=kind, measure=MEASURES[kind],
                         published_hours=f"{start}–{end}", reading_state=state,
                         updated_at=stamp, patients_waiting=queue, wait_h_mm=duration))
    return rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--service", type=str.upper, choices=("ED", "WIC"))
    parser.add_argument("--name", help="part of the facility name")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(source_page=PAGE, notice=NOTICE, timezone="Canberra (Australia/Sydney)")
    try:
        args = parser.parse_args(argv)
        if args.name is not None and not args.name.strip():
            raise InputError("Supply a non-blank facility name")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.canberrahealthservices.act.gov.au"},
                                  timeout=12, max_bytes=200_000)
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.isoformat().replace("+00:00", "Z")
        rows = parse(page, now)
        matches = [r for r in rows if (not args.service or r["service"] == args.service)
                   and (args.name or "").strip().casefold() in r["facility"].casefold()]
        if not matches:
            raise InputError("No matching Canberra facility for these filters")
        reported = [r for r in matches if r["reading_state"] == "reported"]
        meta.update(total_facilities=len(rows), matched=len(matches), paging_complete=True,
                    reported=len(reported), partial=len(reported) != len(matches))
        if reported:
            meta["latest_data"] = max((r["updated_at"] for r in reported), key=timestamp)
        payload = result_envelope(matches, meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, "Australia/Sydney time zone data required", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        payload = error_envelope(6, f"Cannot verify waiting times: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], PAGE, meta["retrieved_at"], file=sys.stderr)
    else:
        print(f"{OWNER} · {PAGE}\n{LICENCE}\nRetrieved {meta['retrieved_at']} · {meta['timezone']}")
        print(f"{meta['reported']} readings for {meta['matched']} matches of {len(rows)} facilities. {NOTICE}")
        for row in matches:
            print(f"{row['facility']} · {row['published_hours']} · {row['reading_state']}")
            if row["updated_at"]:
                print(f"  Updated {row['updated_at']}")
            if row["reading_state"] == "reported":
                print(f"  {row['patients_waiting']} waiting · {row['measure']} {row['wait_h_mm']} (h:mm)")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
