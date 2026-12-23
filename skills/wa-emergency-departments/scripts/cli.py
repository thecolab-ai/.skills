#!/usr/bin/env python3
"""Read the WA Health metropolitan emergency department snapshot."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.health.wa.gov.au"
URL = ("https://" + HOST +
       "/Reports-and-publications/Emergency-Department-activity/Data?report=ed_activity_now")
OWNER = "WA Department of Health"
LICENCE = "© State of Western Australia. Restricted reuse. https://www.health.wa.gov.au/Global-Items/Copyright"
AWST = timezone(timedelta(hours=8), "AWST")
NOTE = ("Metropolitan EDs only. Average wait applies to triage category 4 only. "
        "Patients are seen by clinical urgency. Individual wait times are unknown.")
HEADERS = ["Hospital", "Triage 4 patients average waiting time (minutes)",
           "Number of patients waiting to be seen in ED", "Total patients in ED"]
COLUMNS = ["", "T4 ave wait mins", "in ED waiting", "Total in ED"]


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", cell)).split())


def parse(page, now):
    stamps = re.findall(r"Preview of Emergency Department \(ED\) figures at ([^<]+)<", page)
    tables = re.findall(r"<table class='rg-table zebra'>(.*?)</table>", page, re.S)
    if len(stamps) != 1 or len(tables) != 1 or "</html>" not in page.lower():
        raise ValueError("Missing or incomplete WA Health snapshot")
    fmt = "%A, %d %B %Y %I:%M %p"
    stamp = datetime.strptime(stamps[0].strip(), fmt).replace(tzinfo=AWST)
    if stamps[0].split(",")[0] != stamp.strftime("%A"):
        raise ValueError("Inconsistent report date")
    if not timedelta(minutes=-2) <= now - stamp <= timedelta(minutes=30):
        raise ValueError(f"Stale or future WA Health snapshot at {stamp.isoformat()}")
    table = tables[0]
    headers = [clean(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    body = re.search(r"<tbody>(.*?)</tbody>", table, re.S)
    if headers != HEADERS or not body:
        raise ValueError("Unexpected ED headings or units")
    rows = []
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", body[1], re.S):
        cells = re.findall(r'<td\b[^>]*data-title="([^"]*)"[^>]*>(.*?)</td>', tr, re.S)
        if [key for key, _ in cells] != COLUMNS or tr.count("</td>") != 4:
            raise ValueError("Unexpected ED columns")
        name, *numbers = [clean(value) for _, value in cells]
        if not name or not all(re.fullmatch("[0-9]+", s) for s in numbers):
            raise ValueError("Missing hospital or non-numeric ED figures")
        minutes, waiting, total = map(int, numbers)
        if waiting > total:
            raise ValueError("Waiting patient count exceeds total")
        rows.append(dict(hospital=name, triage_4_average_wait_minutes=minutes,
                         patients_waiting_to_be_seen=waiting, total_patients_in_ed=total))
    if (len(rows) != 10 or body[1].count("</tr>") != len(rows)
            or len({row["hospital"].casefold() for row in rows}) != len(rows)):
        raise ValueError("Changed or incomplete metropolitan hospital list")
    return stamp.isoformat(timespec="minutes"), rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--hospital", help="Case-insensitive hospital name substring")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = args.hospital.strip().casefold() if args.hospital is not None else ""
        if args.hospital is not None and not term:
            raise Invalid("Enter a hospital name")
        data, _, final = nzfetch.fetch_bytes(URL, timeout=10, allowed_hosts=[HOST], max_bytes=500_000)
        if final != URL:
            raise ValueError("Unexpected redirect from WA Health")
        stamp, rows = parse(data.decode("utf-8"), datetime.now(timezone.utc))
        results = [r for r in rows if term in r["hospital"].casefold()]
        if not results:
            raise Invalid("No matching hospital. Omit --hospital to list reported names.")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(total_hospitals=len(rows), returned=len(results), paging_complete=True,
                    time_zone="AWST (UTC+08:00)", scope=NOTE)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER, licence=LICENCE))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, str(exc), provenance(URL, OWNER, licence=LICENCE))


def main(argv):
    result = run(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], URL, file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print(f"{meta['latest_data']} AWST • {meta['returned']} of {meta['total_hospitals']} hospitals")
        print(NOTE)
        for row in result["results"]:
            print("{hospital} • Triage 4 average {triage_4_average_wait_minutes} min • "
                  "{patients_waiting_to_be_seen} waiting • {total_patients_in_ed} in ED".format(**row))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
