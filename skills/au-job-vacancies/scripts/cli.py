#!/usr/bin/env python3
"""Read the latest original ABS job vacancies by state and sector."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.abs.gov.au/statistics/labour/jobs/job-vacancies-australia/latest-release"
OWNER = "Australian Bureau of Statistics"
STATES = ("NSW", "Vic", "Qld", "SA", "WA", "Tas", "NT", "ACT")
COLUMNS = {
    "total": "Job vacancies, states and territories, original",
    "private": "Job vacancies, private sector, states and territories, original",
    "public": "Job vacancies, public sector, states and territories, original",
}


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def release_field(page, label):
    values = re.findall(rf'>{label}</div>\s*<div class="field__item">\s*([^<]+)</div>', page)
    if len(values) != 1:
        raise ValueError(f"expected a single {label} field")
    return values[0].strip()


def figures(table, period):
    root = ET.fromstring(table)
    headers = [th.text for th in root.findall("./thead/tr/th")]
    if headers != [None] + [f"{state} ('000)" for state in STATES]:
        raise ValueError("state columns or units changed")
    rows = root.findall("./tbody/tr")
    if not rows or [r.findtext("th") for r in rows].count(period) != 1 or rows[-1].findtext("th") != period:
        raise ValueError(f"missing or ambiguous latest survey row {period}")
    cells = [cell.text for cell in rows[-1].findall("td")]
    if len(cells) != len(STATES) or any(not re.fullmatch(r"[0-9]+\.[0-9]", v or "") for v in cells):
        raise ValueError("missing or changed vacancy values")
    return list(map(float, cells))


def parse(page, state, today):
    period = datetime.strptime(release_field(page, "Reference period"), "%B %Y").date()
    released = datetime.strptime(release_field(page, "Released"), "%d/%m/%Y").date()
    upcoming = re.findall(r"Next Release ([0-9/]+)<br>\s*<span[^>]*>Job Vacancies, Australia,", page)
    if not upcoming:
        raise ValueError("missing ABS release schedule")
    due = min(datetime.strptime(d, "%d/%m/%Y").date() for d in upcoming)
    if not period <= released <= today <= due or (today - period).days > 180:
        raise ValueError(f"stale or inconsistent ABS release {released}, next due {due}")
    tables = re.findall(r"<table\b[^>]*>.*?</table>", page, re.S)
    values = {}
    for key, title in COLUMNS.items():
        matches = [t for t in tables if f"<caption>{title}</caption>" in t]
        if len(matches) != 1:
            raise ValueError(f"expected one {title} table")
        values[key] = figures(matches[0], period.strftime("%b-%y"))
    results = [{"state": name.upper(), **{key: column[i] for key, column in values.items()}}
               for i, name in enumerate(STATES) if not state or state == name.upper()]
    meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=period.strftime("%Y-%m"))
    meta.update(released=released.isoformat(), next_release=due.isoformat(),
                units="thousands of job vacancies", adjustment="original",
                total=len(STATES), returned=len(results), complete=True)
    return result_envelope(results, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--state", type=str.upper, choices=[s.upper() for s in STATES])
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.abs.gov.au"}, timeout=10, max_bytes=2_000_000)
        return parse(page, args.state, datetime.now(ZoneInfo("Australia/Sydney")).date())
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Sydney time zone required", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify ABS vacancy tables: {exc}", meta)


def main(argv):
    data = lookup(argv)
    error = data.get("error", {})
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"ABS · {meta['latest_data']} · original estimates in thousands of job vacancies")
        print(f"Released {meta['released']} · {meta['returned']} of {meta['total']} states and territories")
        print("State     Total   Private   Public")
        for r in data["results"]:
            print(f"{r['state']:5} {r['total']:9.1f} {r['private']:9.1f} {r['public']:8.1f}")
        print(f"{URL}\nCC BY 4.0 · retrieved {meta['retrieved_at']}")
    return error.get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
