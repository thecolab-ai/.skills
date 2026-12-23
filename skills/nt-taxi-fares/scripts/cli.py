#!/usr/bin/env python3
"""Read published taxi rates and prepaid estimates for declared NT areas."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://nt.gov.au/driving/industry/commercial-passenger-vehicles/taxi-areas-meters-and-fares"
OWNER = "Northern Territory Government"
ZONE = timezone(timedelta(hours=9, minutes=30))
AREAS = ("Darwin and Palmerston", "Alice Springs", "Katherine", "Tennant Creek", "Nhulunbuy (Gove)")
HEADERS = {
    "rates": ["", "Flagfall", "Rate per kilometre", "Waiting time", "High occupancy (5 or more)"],
    "prepaid": ["Distance", "Estimated fare for up to 4 passengers", "Estimated fare for 5 or more passengers"],
}
PERIODS = ["Monday to Friday - 6am to 6pm",
           "Monday to Friday - 6pm to 6am All day Saturday, Sunday and public holidays"]
DISTANCES = [f"{i}km" for i in range(5, 41, 5)]
CASH = r"\$[1-9]\d*(?:\.\d{1,2})?"
HIDDEN = re.compile(r"<(?:s|strike|del|template|style|script)\b|\bhidden\b|display\s*:\s*none|line-through"
                    r"|\bd-none\b|visibility\s*:\s*collapse|\ufffd", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def conditions(page, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("<!--" not in page and "</html>" in page and not re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I),
            "Truncated or paginated page")
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp).date()
    body, = re.findall(r"<h2>Taxi fares</h2>(.*?)<h3>Other fees, conditions and exemptions</h3>", page, re.S)
    # Accordion assets sit between areas. Discard these before checking visibility.
    body = re.sub(r"<script\b.*?</script>", "", body, flags=re.S)
    regular, prepaid = body.split("<h2>Prepaid fares</h2>")
    extra, = re.findall(r"<h3>Other fees, conditions and exemptions</h3>(.*?)</ul>", page, re.S)
    outside = re.sub(r"<table\b.*?</table>", "", body, flags=re.S)
    require(not HIDDEN.search(html.unescape(outside + extra)), "Hidden or withdrawn terms")
    intro = clean(regular.split('<h3 class=')[0])
    stamp, = re.findall(r"Rates are current as of (\d+ \w+ \d{4})\.", intro)
    rates_date = datetime.strptime(stamp, "%d %B %Y").date()
    require(rates_date <= modified <= today and (today-rates_date).days <= 550, "Stale or inconsistent dates")
    high, = re.findall(r"High occupancy rate (.*?) Read about the flagfall", intro)
    request, = re.findall(r"<p>(Taxi drivers can request.*?)</p>", prepaid, re.S)
    fees = [clean(s) for s in re.findall(r"<li>(.*?)</li>", extra, re.S)]
    require("maximum set fare" in intro and "5 or more people" in high and "more than 5 passengers" in high
            and "public holidays" in high and "estimated taxi fare" in request
            and re.search(r"between (?:[1-9]|1[0-2])pm and (?:[1-9]|1[0-2])am, 7 days", request)
            and len(fees) == 4 and "not part of the metered taxi fare" in fees[0]
            and re.search(r"\d+(?:\.\d+)?% surcharge", fees[1]) and re.search(CASH + " cleaning fee", fees[2])
            and "Transport Subsidy Scheme" in fees[3] and "prepay" in fees[3], "Changed fare conditions")
    return modified, rates_date, dict(high_occupancy=high, prepayment=clean(request), fees_and_exemptions=fees), {
        "rates": regular, "prepaid": prepaid}


def cells(row):
    require(not HIDDEN.search(html.unescape(row)) and not re.search(r"\b(?:col|row)span\b", row, re.I),
            "Hidden or merged cells")
    fields = [clean(v) for _, v in re.findall(r"<(t[hd])\b[^>]*>(.*?)</\1>", row, re.S)]
    require(len(fields) == len(re.findall(r"<t[hd]\b", row)) and fields, "Missing cell")
    return fields


def amounts(section, area, fields):
    label = fields[0]
    tennant = area == "Tennant Creek"
    require(len(fields) == len(HEADERS[section]) - int(tennant), "Column count")
    if section == "prepaid":
        require(all(re.fullmatch(CASH, v) for v in fields[1:]), "Invalid prepaid estimate")
        return dict(distance=label, up_to_4=fields[1], five_or_more=None if tennant else fields[2])
    _, flag, rate, wait, *high = fields
    trip = tennant and label == PERIODS[0]
    if trip:
        require(flag == wait == "N/A" and re.fullmatch(CASH + " per trip", rate), "Unverified trip rate")
    else:
        require(re.fullmatch(CASH, flag) and re.fullmatch(CASH + (" per km" if tennant else ""), rate)
                and re.fullmatch(r"[1-9]\d* cents for every [1-9]\d*(?:\.\d+)? seconds", wait),
                "Invalid flagfall, rate or wait")
        if high:
            require(re.fullmatch(r"Flagfall \+ wait time \+ " + CASH + " per km", high[0]),
                    "Invalid high occupancy rate")
    return dict(period=label, flagfall=flag, rate=rate if tennant else rate + " per km",
                waiting=wait, high_occupancy=high[0] if high else None)


def parse(section, source):
    chunks = re.split(r'<h3 class="card-header[^"]*"[^>]*>', source)[1:]
    panels = [s.split("</h3>", 1) for s in chunks]
    require(len(panels) == len(AREAS) == source.count("<table")
            and {clean(k) for k, v in panels} == set(AREAS), "Changed taxi areas or table count")
    results, skipped = [], []
    labels = PERIODS if section == "rates" else DISTANCES
    for heading, block in panels:
        area = clean(heading)
        try:
            table, = re.findall(r"<table\b.*?</table>", block, re.S)
            layout = re.sub(r"<tr\b.*?</tr>", "", table, flags=re.S)
            require(not HIDDEN.search(html.unescape(layout)), "Hidden table or row group")
            rows = re.findall(r"<tr\b.*?</tr>", table, re.S)
            require(len(re.findall(r"<t[dh]\b", table)) == sum(len(re.findall(r"<t[dh]\b", r)) for r in rows),
                    "Unexpected cells outside rows")
            expected = HEADERS[section][:-1] if area == "Tennant Creek" else HEADERS[section]
            require(len(rows) == table.count("<tr") and rows and cells(rows[0]) == expected,
                    "Changed columns")
            special = None
            if section == "rates" and area in ("Tennant Creek", "Nhulunbuy (Gove)"):
                special = clean(block.split("</table>")[1]).split(" Open all")[0]
                require(re.fullmatch("In " + re.escape(area) + " special journeys are charged at: " + CASH
                                     + " for the first hour " + CASH + r" for each following hour or part of that\.",
                                     special), "Changed special journey conditions")
        except ValueError as exc:
            skipped.append(dict(section=section, area=area, reason=str(exc)))
            continue
        parsed = []
        for pos, row in enumerate(rows[1:], 1):
            try:
                fields = cells(row)
                require(fields[0] in labels, "Unrecognized period or distance")
                parsed.append((fields[0], amounts(section, area, fields)))
            except ValueError as exc:
                skipped.append(dict(section=section, area=area, row=pos, reason=str(exc)))
        counts = Counter(k for k, v in parsed)
        for label in labels:
            if counts[label] != 1:
                skipped.append(dict(section=section, area=area, label=label, reason="Missing or repeated row"))
        for label, item in parsed:
            if counts[label] == 1:
                if special:
                    item["special_journeys"] = special
                results.append(dict(section=section, area=area, **item))
    return results, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--section", choices=HEADERS)
    parser.add_argument("--area", help="area name or unique substring")
    parser.add_argument("--json", action="store_true", help="JSON is the default output")
    meta = provenance(URL, OWNER, licence="NT Government copyright. Restricted reuse.")
    try:
        args = parser.parse_args(argv)
        area = None
        if args.area is not None:
            query = args.area.strip().casefold()
            matches = [a for a in AREAS if query in a.casefold()]
            if len(matches) != 1:
                raise Invalid("Choose one area from " + ", ".join(AREAS))
            area = matches[0]
        page = nzfetch.fetch_text(URL, allowed_hosts={"nt.gov.au"}, timeout=16, max_bytes=500000)
        meta.update(provenance(URL, OWNER))
        modified, rates_date, notes, sections = conditions(page, datetime.now(ZONE).date())
        rows, issues = [], []
        for key, block in sections.items():
            if args.section and args.section != key:
                continue
            batch, errors = parse(key, block)
            rows.extend(r for r in batch if not area or r["area"] == area)
            issues.extend(e for e in errors if not area or e["area"] == area)
        require(rows, "No verified rows for this request")
        expected = (1 if area else len(AREAS)) * {None: 10, "rates": 2, "prepaid": 8}[args.section]
        meta.update(page_modified=modified.isoformat(), rates_as_of=rates_date.isoformat(), prepaid_as_of=None,
                    latest_data=modified.isoformat(), currency="AUD", time_zone="Australia/Darwin (ACST UTC+09:30)",
                    note="Maximum fares in declared taxi areas. Prepaid figures are estimates only. "
                         "A null passenger column means the source does not list it.",
                    conditions=notes, expected_rows=expected, returned=len(rows), paging_complete=True,
                    partial=bool(issues), skipped_count=expected-len(rows), issues=issues)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify taxi tables: {exc}", meta)


if __name__ == "__main__":
    data = lookup(sys.argv[1:])
    print(json.dumps(data, ensure_ascii=False))
    sys.exit(data.get("error", {}).get("code", 0))
