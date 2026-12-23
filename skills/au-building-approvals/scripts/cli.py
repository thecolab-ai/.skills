#!/usr/bin/env python3
"""Read the latest ABS dwelling approvals by state and adjustment basis."""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.abs.gov.au/statistics/industry/building-and-construction/building-approvals-australia/latest-release"
OWNER = "Australian Bureau of Statistics"
STATES = {
    "NSW": "New South Wales", "VIC": "Victoria", "QLD": "Queensland", "SA": "South Australia",
    "WA": "Western Australia", "TAS": "Tasmania", "NT": "Northern Territory",
    "ACT": "Australian Capital Territory", "AUS": "Australia",
}
BASES = ("seasonally adjusted", "trend")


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


def measure(count, change, unavailable):
    if unavailable and (count, change) == ("na", "na"):
        return None
    if (unavailable or not re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})*|[1-9]\d*", count or "")
            or not re.fullmatch(r"-?\d+\.\d", change or "") or float(change) < -100):
        raise ValueError("unexpected approvals count, percentage change or missing value")
    return dict(count=int(count.replace(",", "")), monthly_change_pct=float(change))


def table_values(table, basis):
    root = ET.fromstring(table.replace("&nbsp;", " "))
    headings = [[(cell.text or "").strip() for cell in row] for row in root.findall("./thead/tr")]
    if headings != [[""] + ["Private sector houses"] * 2 + ["Total dwelling units approved"] * 2,
                    ["(no.)", "Monthly change (%)"] * 2]:
        raise ValueError("unexpected approvals headings or units")
    rows = root.findall("./tbody/tr")
    if [row.findtext("th") for row in rows] != list(STATES.values()):
        raise ValueError("missing, reordered or duplicate jurisdiction")
    data = {}
    for state, row in zip(STATES, rows):
        houses, h_pct, total, t_pct = [cell.text for cell in row.findall("td")]
        data[state] = dict(private_sector_houses=measure(houses, h_pct, state in ("TAS", "NT", "ACT")),
                           total_dwellings=measure(total, t_pct, basis == BASES[0] and state in ("NT", "ACT")))
    return data


def parse(page, state, today):
    period = datetime.strptime(release_field(page, "Reference period"), "%B %Y").date()
    released = datetime.strptime(release_field(page, "Released"), "%d/%m/%Y").date()
    upcoming = re.findall(r"Next Release ([0-9/]+)<br>\s*<span[^>]*>Building Approvals, Australia, ([^<]+)</span>", page)
    following = (period + timedelta(days=32)).replace(day=1)
    dates = [datetime.strptime(d, "%d/%m/%Y").date() for d, name in upcoming
             if name == following.strftime("%B %Y")]
    if not dates or "</html>" not in page:
        raise ValueError("missing release schedule or incomplete page")
    due = min(dates)
    if not following <= released <= today <= due or (today - period).days > 110:
        raise ValueError(f"stale or inconsistent ABS release {released}, next due {due}")
    tables = re.findall(r"<table\b[^>]*>.*?</table>", page, re.S)
    values = {}
    for basis in BASES:
        caption = f"<caption>Dwellings approved, states and territories, {basis} (a)</caption>"
        matches = [table for table in tables if caption in table]
        if len(matches) != 1:
            raise ValueError(f"expected one {basis} table")
        values[basis] = table_values(matches[0], basis)
    results = [dict(state=key, name=name, seasonally_adjusted=values[BASES[0]][key], trend=values[BASES[1]][key])
               for key, name in STATES.items() if not state or state == key]
    meta = provenance(URL, OWNER, licence="CC BY 4.0", latest_data=period.strftime("%Y-%m"))
    meta.update(released=released.isoformat(), next_release=due.isoformat(),
                units="dwelling units approved and monthly percentage change",
                missing="null means ABS does not publish this estimate",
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
        return error_envelope(6, f"Cannot verify ABS approvals tables: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
