#!/usr/bin/env python3
"""Read one Tasmania Health emergency department wait display."""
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

ROOT = ("https://www.health.tas.gov.au/patients/going-hospital/emergency-departments/"
        "emergency-department-waiting-times-tasmanias-public-hospitals")
HOSPITALS = {"hobart": "Royal Hobart", "launceston": "Launceston General",
             "mersey": "Mersey Community", "north-west": "North West Regional"}
ZONE = "Australia/Hobart"
OWNER = "Tasmanian Department of Health"
LICENCE = "Tasmanian Government. Non-commercial reproduction with attribution."
NOTE = ("Average for non-critical cases over the previous two hours. No individual waiting time "
        "or order of treatment is guaranteed. Do not use for triage or to delay emergency care.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def single(pattern, section):
    matches = re.findall(pattern, section, re.S)
    if len(matches) != 1:
        raise ValueError(f"Expected one match for {pattern}")
    return matches[0]


def parse(page, hospital, now):
    if "</html>" not in page or 'rel="next"' in page:
        raise ValueError("Incomplete hospital page")
    level, timestamp, card, printed = single(
        r'ed-wait-time--viewmode-default ([a-z]+)" data-extract-time="(\d{10})">(.*?)'
        r'<span>Last updated </span>\s*<div class="field__item">([^<]+)</div>', page)
    if text(single(r"<h3>(.*?)</h3>", card)) != hospital + " ED":
        raise ValueError("Wrong emergency department")
    labels = re.findall(r'<div class="busy-rating ([a-z]+)-indicator">\s*<span([^>]*)>([^<]+)</span>', card)
    if ([(k, label) for k, _, label in labels] != [("normal", "Normal"), ("busy", "Busy"), ("verybusy", "Very Busy")]
            or any(attr != ("" if key == level else ' aria-label="-"') for key, attr, _ in labels)):
        raise ValueError("Activity indicators missing or conflicting")
    active = [label for key, _, label in labels if key == level]
    if len(active) != 1:
        raise ValueError("Unknown ED activity")
    prefix = text(single(r'class="wait-time-prefix">(.*?)</div>', card))
    wait = text(single(r'field--name-field-average-wait-time [^>]+>(.*?)</div>', card))
    suffix = text(single(r'class="wait-time-suffix">(.*?)</div>', card))
    if (prefix != "and the average waiting time is:" or suffix != "for non-critical cases"
            or not re.search(r"\d", wait) or not re.search(r"\b(?:hours?|minutes?)\b", wait, re.I)):
        raise ValueError("Missing or unexpected non-critical wait label or units")
    stamp = datetime.fromtimestamp(int(timestamp), timezone.utc)
    local = stamp.astimezone(ZoneInfo(ZONE))
    check = datetime.strptime(printed, "%I:%M%p | %d %B %Y")
    if check != local.replace(tzinfo=None, second=0, microsecond=0):
        raise ValueError("Displayed time disagrees with extract timestamp")
    if not 0 <= (now - stamp).total_seconds() <= 1800:
        raise ValueError(f"Stale or future wait display at {local.isoformat()}")
    return dict(hospital=hospital, activity=active[0], average_wait=wait, cases="non-critical",
                averaging_period_hours=2, updated=local.isoformat())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("hospital", choices=HOSPITALS)
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None
    try:
        args = parser.parse_args(argv)
        hospital = HOSPITALS[args.hospital] + " Hospital"
        url += "/" + hospital.lower().replace(" ", "-") + "-emergency-department-average-waiting-times"
        page = nzfetch.fetch_text(url, allowed_hosts={"www.health.tas.gov.au"}, timeout=12, max_bytes=500_000)
        if not page.strip():
            raise nzfetch.Blocked("Empty response. This source may require an Australian connection.")
        row = parse(page, hospital, datetime.now(timezone.utc))
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=row["updated"])
        meta.update(timezone=ZONE, listed=1, returned=1, paging_complete=True, scope_url=ROOT, warning=NOTE)
    except InputError as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing system timezone data"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except (ValueError, OverflowError, OSError) as exc:
        code, message = 6, f"Unverified ED data: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope([row], meta), ensure_ascii=False))
        else:
            print(f"{row['hospital']} ED | {row['activity']} | {row['average_wait']}")
            print(NOTE)
            print(f"Updated {row['updated']} ({ZONE})")
            print(OWNER, url, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
