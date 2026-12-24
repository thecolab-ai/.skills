#!/usr/bin/env python3
"""Read SA Health's Inpatient General Bed Status table on its ambulance dashboard."""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.sahealth.sa.gov.au"
ROOT = f"https://{HOST}/wps/themes/html/Portal/js/OBI_DATA/"
URL = ROOT + "json/MHS003.json"
NOTICE = ROOT + "json/MHS_Message_Board_Alert.json"
DASHBOARD = ROOT + "MHSDashboard_rwd.html"
OWNER = "SA Health, Government of South Australia"
LICENCE = "© Government of South Australia. CC BY 4.0 unless otherwise stated."
ZONE = "Australia/Adelaide"
HOSPITALS = {
    "FMC": "Flinders Medical Centre", "LMH": "Lyell McEwin Hospital",
    "MH": "Modbury Hospital", "NHS": "Noarlunga Hospital",
    "RAH": "Royal Adelaide Hospital", "TQEH": "The Queen Elizabeth Hospital",
}
NOTE = ("WFB counts patients in ED waiting for a general bed after admission. "
        "Occ (patients) and Base (beds) retain the table labels. Tooltips refer to overnight "
        "general wards but the help page uses broader hospital terms. Scope uncertain. "
        "Counts can change between panel timestamps. Individual reading times are unknown. "
        "Free beds, individual delays and suitability for care are unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    return nzfetch.fetch_json(url, allowed_hosts=[HOST], timeout=12, max_bytes=64000)


def parse(data, now):
    if not isinstance(data, list) or len(data) != len(HOSPITALS) + 1 or not all(isinstance(r, dict) for r in data):
        raise ValueError("Missing or changed hospital roster")
    # The source appends one blank record that the dashboard hides.
    end = data[-1]
    if (end["HOSP_TYPE"], end["HOSP_SHORT"], end["DTM1"], end["WFB"], end["OCC"], end["BASE"]) != (
            "", None, None, "0", "0", None):
        raise ValueError("Missing or changed end record")
    if {r["HOSP_SHORT"] for r in data[:-1]} != set(HOSPITALS):
        raise ValueError("Duplicate or unknown hospital")
    stamp = data[0]["DTM1"]
    local = datetime.strptime(stamp, "%d/%m/%Y %H:%M").replace(tzinfo=ZoneInfo(ZONE))
    if local.utcoffset() != local.replace(fold=1).utcoffset():
        raise ValueError("Ambiguous or nonexistent Adelaide time")
    age = now - local.astimezone(timezone.utc)
    if age < timedelta(0):
        raise ValueError(f"Future inpatient status at {local.isoformat()}")
    rows, skipped = [], []
    for r in data[:-1]:
        if r["HOSP_TYPE"] != "METRO" or r["DTM1"] != stamp:
            raise ValueError("Mixed coverage or dates")
        code = r["HOSP_SHORT"]
        fields = ("WFB", "OCC", "BASE")
        bad = [key for key in fields if not isinstance(r.get(key), str) or not re.fullmatch("[0-9]{1,5}", r[key])]
        if bad:
            skipped.append(dict(code=code, hospital=HOSPITALS[code], invalid_fields=bad))
            continue
        rows.append(dict(code=code, hospital=HOSPITALS[code], **{key: int(r[key]) for key in fields}))
    return rows, local.isoformat(), age, skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--hospital", type=str.upper, choices=HOSPITALS)
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = fetch(URL)
        if fetch(NOTICE) != []:
            raise ValueError("Check dashboard for a notice or changed alert feed")
        rows, stamp, age, skipped = parse(data, datetime.now(timezone.utc))
        minutes = age // timedelta(minutes=1)
        stale = age > timedelta(minutes=90)
        warning = NOTE
        if stale:
            warning = (f"Stale snapshot (panel stamp {minutes} full minutes old), current counts unknown. "
                       "Use only as a historical reading. " + NOTE)
        matches = [r for r in rows if not args.hospital or r["code"] == args.hospital]
        if skipped:
            warning += " Skipped invalid counts for " + ", ".join(
                f'{r["code"]} ({", ".join(r["invalid_fields"])})' for r in skipped) + "."
        if not matches:
            raise ValueError(warning)
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(dashboard=DASHBOARD, timezone=ZONE, total=len(HOSPITALS), returned=len(matches),
                    skipped=skipped, skipped_count=len(skipped),
                    paging_complete=True, warning=warning, age_minutes=minutes, stale=stale, partial=stale or bool(skipped))
    except (ValueError, KeyError, TypeError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        message = ("Network error" if code in (4, 5) else "Bed counts unknown") + f": {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(DASHBOARD, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, DASHBOARD, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(result_envelope(matches, meta), ensure_ascii=False))
    else:
        print(f"{OWNER} | {stamp} {ZONE} | {len(matches)} of {len(HOSPITALS)} hospitals")
        print(warning)
        for r in matches:
            print(f"{r['code']} {r['hospital']} | WFB {r['WFB']} | Occ {r['OCC']} | Base {r['BASE']}")
        print(DASHBOARD, "retrieved", meta["retrieved_at"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
