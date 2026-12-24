#!/usr/bin/env python3
"""Read SA Health's metropolitan emergency department snapshot."""
import argparse
from collections import Counter
import json
import math
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch  # noqa: E402

HOST = "www.sahealth.sa.gov.au"
BASE = "https://" + HOST + "/wps/themes/html/Portal/js/OBI_DATA/"
DASHBOARD = BASE + "EDDashboard.html"
DATA = BASE + "json/ED001.json"
MESSAGE = BASE + "json/ED_Message_Board.json"
OWNER = "SA Health, Government of South Australia"
LICENCE = "© Government of South Australia. CC BY 4.0 unless otherwise stated."
HOSPITALS = {
    "FMC": "Flinders Medical Centre",
    "LMH": "Lyell McEwin Hospital",
    "MH": "Modbury Hospital",
    "NHS": "Noarlunga Hospital",
    "RAH": "Royal Adelaide Hospital",
    "TQEH": "The Queen Elizabeth Hospital",
    "WCH": "Women's and Children's Hospital",
}
NOTE = ("Average minutes from arrival to assessment by an ED clinician over the two hours ending at the snapshot, "
        "excluding high priority cases. Individual waiting time unknown. "
        "This snapshot cannot predict a wait or determine where to seek care.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    return nzfetch.fetch_json(url, allowed_hosts=[HOST], max_bytes=100_000, timeout=12)


def instant(value, now):
    local = datetime.strptime(value, "%Y-%m-%dT%H:%M:%S")
    zone = ZoneInfo("Australia/Adelaide")
    first = local.replace(tzinfo=zone)
    if first.utcoffset() != first.replace(fold=1).utcoffset():
        raise ValueError("Ambiguous or nonexistent Adelaide dashboard time")
    if not -timedelta(minutes=2) <= now - first.astimezone(timezone.utc) <= timedelta(hours=6):
        raise ValueError("Stale or future dashboard timestamp " + first.isoformat())
    return first.isoformat()


def count(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9]+", value):
        raise ValueError("Unknown patient or treatment area count")
    return int(value)


def parse(data, now):
    if not isinstance(data, list) or not data:
        raise ValueError("Empty or changed ED snapshot")
    counts = Counter(item["HOSP_SHORT"] for item in data)
    skipped = []
    rows = []
    stamp = data[0]["DTM"]
    for i, item in enumerate(data):
        code = item["HOSP_SHORT"]
        # The source appends one all-null sentinel.
        if code is None and i == len(data)-1 and all(v is None for v in item.values()):
            continue
        if code not in HOSPITALS or item["DTM"] != stamp:
            raise ValueError("Unexpected hospital or mixed timestamps")
        try:
            if counts[code] > 1:
                raise ValueError("Repeated hospital")
            wait = item["AVG_WAIT"]
            if wait not in (None, "") and not re.fullmatch(r"[0-9]{1,5}(?:\.[0-9]+)?", wait):
                raise ValueError("Unexpected average wait value")
            rows.append(dict(code=code, hospital=HOSPITALS[code], waiting_to_be_seen=count(item["WTBS"]),
                             commenced_treatment=count(item["COM_TREAT"]), treatment_areas=count(item["CAP"]),
                             average_wait_minutes=float(wait) if wait else None))
        except (ValueError, KeyError, TypeError):
            reason = "Repeated hospital" if counts[code] > 1 else "Unverified count or wait"
            skipped.append(dict(position=i + 1, code=code, hospital=HOSPITALS[code], reason=reason))
    if not set(HOSPITALS).issubset(counts):
        raise ValueError("Incomplete hospital coverage")
    return instant(stamp, now), rows, skipped


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--hospital", help="Hospital code or part of the name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        codes = list(HOSPITALS)
        if args.hospital is not None:
            term = args.hospital.strip()
            codes = ([term.upper()] if term.upper() in HOSPITALS else
                     [c for c, name in HOSPITALS.items() if plain(term) and plain(term) in plain(name)])
            if not codes:
                raise Invalid("Unknown hospital. Use a name or one of " + ", ".join(HOSPITALS))
        board = fetch(MESSAGE)
        if board != [{"ID": "", "Message": ""}]:
            raise ValueError("Dashboard message or changed notice feed. Check " + DASHBOARD)
        data = fetch(DATA)
        now = datetime.now(timezone.utc)
        stamp, rows, skipped = parse(data, now)
        age = max(0, math.ceil((now - datetime.fromisoformat(stamp)).total_seconds() / 60))
        stale = age > 60
        warning = f"STALE snapshot ({age} minutes old), current counts unknown. " if stale else ""
        results = [r for r in rows if r["code"] in codes]
        meta = provenance(DATA, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(age_minutes=age, stale=stale, total=len(HOSPITALS), matches=len(results), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    dashboard=DASHBOARD, message_source=MESSAGE, time_zone="Australia/Adelaide", note=warning + NOTE)
        if not results:
            return error_envelope(6, "No verified counts for " + ", ".join(codes), meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(DATA, OWNER, licence=LICENCE))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Adelaide timezone data required", provenance(DATA, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(DATA, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return error_envelope(6, f"Invalid ED data: {exc}", provenance(DATA, OWNER, licence=LICENCE))


def main(argv):
    result = run(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], DASHBOARD, file=sys.stderr)
    else:
        print(OWNER, DATA, "retrieved", meta["retrieved_at"])
        print("{latest_data} Adelaide • {matches} of {total} EDs".format(**meta))
        print(meta["note"])
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], "rows:", meta["skipped"])
        for r in result["results"]:
            wait = r["average_wait_minutes"]
            print("{hospital} ({code}) • waiting {waiting_to_be_seen} • commenced treatment "
                  "{commenced_treatment} • treatment areas {treatment_areas}".format(**r),
                  "• average wait", "unknown" if wait is None else f"{wait} min")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
