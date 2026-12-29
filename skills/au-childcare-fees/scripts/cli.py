#!/usr/bin/env python3
"""Read Australian average hourly fees from the latest Child Care Subsidy report."""
import argparse
import calendar
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urljoin
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

HOST = "www.education.gov.au"
PATH = "/early-childhood/about/data-and-reports/quarterly-reports"
INDEX = f"https://{HOST}{PATH}"
OWNER = "Australian Government Department of Education"
LICENCE = "© Commonwealth of Australia, CC BY 4.0 with exclusions"
NOTE = ("Reported averages exclude In Home Care. State figures cover Centre Based Day Care only. "
        "No individual prices, fee caps or out-of-pocket costs.")
STATES = dict(NSW="New South Wales", VIC="Victoria", QLD="Queensland", SA="South Australia",
              WA="Western Australia", TAS="Tasmania", NT="Northern Territory",
              ACT="Australian Capital Territory", AUS="Australia")
CARE = dict(centre="Centre Based Day Care", family="Family Day Care", oshc="Outside School Hours Care",
            total="Total")
MONTHS = {"March": 3, "June": 6, "September": 9, "December": 12}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def option(value, options):
    query = plain(value)
    return next((k for k, label in options.items() if query in (plain(k), plain(label))), query)


def clean(fragment):
    return " ".join(html.unescape(re.sub("<[^>]*>", " ", fragment)).replace("\ufeff", "").split())


def page(url):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, allowed_hosts={HOST}, timeout=18, max_bytes=1_500_000)
    if final != url:
        raise ValueError("Unexpected report redirect")
    data = body.decode("utf-8", "replace")
    data = re.sub(r"<!--.*?-->|<template\b[^>]*>.*?</template>", "", data, flags=re.S | re.I)
    links = re.findall(r'''<link\b[^>]*\srel\s*=\s*(?:"canonical"|'canonical'|canonical(?=\s|/?>))[^>]*>''',
                       data, re.I)
    canonicals = re.findall(r'''\shref\s*=\s*(["'])([^"']+)\1''', links[0], re.I) if len(links) == 1 else []
    if ([urljoin(final, html.unescape(href)) for _, href in canonicals] != [final] or "</html>" not in data
            or re.search(r"""\brel\s*=\s*['"]?next\b""", data, re.I) or "\ufffd" in data
            or re.search(r"<title\b[^>]*>[^<]*(?:unavailable|maintenance|error 50[0234]|"
                         r"bad gateway|gateway timeout|internal server error)", data, re.I)):
        raise ValueError("Incomplete, paginated or unexpected report page")
    return data


def latest(index, today):
    if "Quarterly reports on usage, services, fees and subsidies" not in index:
        raise ValueError("Quarterly report index missing")
    periods = re.findall(r"\b(March|June|September|December) quarter (20\d\d)\b", clean(index))
    if not periods:
        raise ValueError("No reporting periods")
    month, year = max(periods, key=lambda x: (x[1], MONTHS[x[0]]))
    label = f"{month} quarter {year}"
    slug = label.lower().replace(" ", "-")
    links = set(re.findall(rf'href="({PATH}/(?:child-care-subsidy-data-report-)?{slug})"', index))
    cards = re.findall(r'<a href="([^"]+)" class="paragraph paragraph--type--featured-card[^"]*">', index)
    if len(links) != 1 or not cards or cards[0] not in links:
        raise ValueError("Cannot identify the newest quarter link")
    y, m = int(year), MONTHS[month]
    end = date(y, m, calendar.monthrange(y, m)[1])
    if end > today:
        raise ValueError("Future reporting quarter")
    return f"https://{HOST}{links.pop()}", label, end


def chart(report, heading, title, labels):
    tables = re.findall(r'<table\b[^>]*\bid="([^"]+)"[^>]*>(.*?)</table>', report, re.S)
    matches = []
    for key, body in tables:
        headers = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", body, re.S)]
        if headers == [heading, "Average hourly fee"]:
            matches.append((key, body))
    if len(matches) != 1:
        raise ValueError(f"Missing or repeated {heading} fee table")
    key, body = matches[0]
    scripts = [s for s in re.findall(r"<script\b[^>]*>(.*?)</script>", report, re.S)
               if f'table: "{key}"' in s]
    if len(scripts) != 1 or f'text: "{title}"' not in scripts[0]:
        raise ValueError("Fee chart title or period changed")
    bodies = re.findall(r"<tbody\b[^>]*>(.*?)</tbody>", body, re.S)
    if len(bodies) != 1:
        raise ValueError("Missing fee table body")
    records = re.findall(r"<tr\b[^>]*>(.*?)</tr>", bodies[0], re.S)
    if len(records) != bodies[0].count("<tr") or len(records) != bodies[0].count("</tr>"):
        raise ValueError("Incomplete fee table")
    found, skipped = defaultdict(list), []
    for i, record in enumerate(records, 1):
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", record, re.S)]
        if not cells or cells[0] not in labels:
            name = f" ({cells[0]})" if cells and cells[0] else ""
            skipped.append(f"{heading} row {i}{name}")
            continue
        valid = (len(cells) == 2 and record.count("<td") == record.count("</td>") == 2
                 and not re.search(r"<(?:s|strike|del)\b|line-through|(?:row|col)span=", record, re.I)
                 and re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,2})?", cells[1]))
        found[cells[0]].append((i, Decimal(cells[1]) if valid else None))
    fees = {}
    missing = []
    for label in labels:
        values = found[label]
        if not values:
            missing.append(label)
        elif len(values) != 1 or values[0][1] is None:
            skipped.extend(f"{label} row {i}" for i, _ in values)
        else:
            fees[label] = f"{values[0][1]:.2f}"
    return fees, skipped, missing


def read_report(report, label, end, today):
    report = visible_html(report, keep_scripts=True)
    headings = re.findall(r"<h1\b[^>]*>(.*?)</h1>", report, re.S)
    if [clean(h) for h in headings] != [f"Child Care Subsidy data report – {label}"]:
        raise ValueError("Report heading does not match quarter")
    dates = re.findall(r'name="dcterms.date" content="scheme=dcterms.ISO8601; ([^"]+)"', report)
    if len(dates) != 1 or not end <= datetime.fromisoformat(dates[0]).date() <= today:
        raise ValueError("Missing or inconsistent report date")
    national, skipped, missing = chart(report, "Care type", f"Average hourly fee by care type – {label}",
                                       CARE.values())
    states, bad, gaps = chart(report, "State or territory",
                              f"Average hourly fee for Centre Based Day Care by state and territory – {label}",
                              STATES.values())
    # The charts share one national observation. Never choose between conflicting values.
    centre = states.pop("Australia", None)
    if centre is not None:
        if CARE["centre"] in national and centre != national[CARE["centre"]]:
            raise ValueError("National Centre Based Day Care fees disagree")
        national[CARE["centre"]] = centre
    rows = [dict(state="AUS", care_type=k, average_hourly_fee_aud=v) for k, v in national.items()]
    # Quote only the Department's own change for the same national total.
    prose = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", report, flags=re.S | re.I)
    comparisons = re.findall(
        r"<h3>Fees</h3>\s*<p>(The average hourly fee was \$(\d+\.\d{2}), "
        r"(?:up|down) \d+(?:\.\d+)?% from (\w+ quarter \d{4})\.)</p>", prose)
    if len(comparisons) == 1:
        sentence, fee, previous = comparisons[0]
        if fee == national.get(CARE["total"]) and previous == f"{label[:-4]}{end.year - 1}":
            next(r for r in rows if r["care_type"] == CARE["total"])["annual_comparison"] = sentence
    rows.extend(dict(state=k, care_type=CARE["centre"], average_hourly_fee_aud=states[v])
                for k, v in STATES.items() if v in states)
    return rows, skipped + bad, missing + gaps, dates[0]


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--state", type=lambda s: option(s, STATES), choices=STATES, help="AUS for national averages")
    parser.add_argument("--care", type=lambda s: option(s, CARE), choices=CARE, help="total is the published national average")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if args.state not in (None, "AUS") and args.care not in (None, "centre"):
            raise Invalid("Only centre fees are published by state in these charts")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        url, label, end = latest(page(INDEX), today)
        rows, skipped, missing, stamp = read_report(page(url), label, end, today)
        results = [r for r in rows if (not args.state or args.state == r["state"])
                   and (not args.care or CARE[args.care] == r["care_type"])]
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=end.isoformat())
        meta.update(quarter=label, report_date=stamp, units="AUD per hour", note=NOTE, returned=len(results),
                    total=len(rows), paging_complete=True, partial=bool(skipped or missing),
                    skipped_count=len(skipped), skipped=skipped, missing=missing)
        if (today - end).days > 210:
            meta["note"] += " The latest quarter is over 210 days old. Information may be stale."
        if not results:
            return error_envelope(6, "No verified fee for this selection. Amount unknown.", meta)
        return result_envelope(results, meta)
    except (ValueError, ZoneInfoNotFoundError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.IncompleteResponse, nzfetch.ResponseTooLarge)):
            code = 6
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify childcare fees: "}
        return error_envelope(code, prefix.get(code, "") + str(exc), provenance(url, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print("{publisher} | {licence}\n{source_url}\n{quarter} | report {report_date} | retrieved {retrieved_at}".format(**m))
        print("Average hourly fees | {units} | {returned} of {total} verified\n{note}".format(**m))
        if m["partial"]:
            print("Partial. Skipped {skipped_count} {skipped}. Missing {missing}.".format(**m))
        for row in data["results"]:
            print("{state} | {care_type} | ${average_hourly_fee_aud}".format(**row))
            if "annual_comparison" in row:
                print(row["annual_comparison"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
