#!/usr/bin/env python3
"""Read the NCA weekly Lake Burley Griffin water quality table."""
import argparse
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.nca.gov.au/environment/lake-burley-griffin/water-quality"
COPYRIGHT = "© Commonwealth of Australia 2014. Retain the notice at https://www.nca.gov.au/copyright"
NOTICE = ("Weekly NCA report for the stated sample date only. Conditions may have changed. "
          "No independent safety or closure check.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", cell)).split())


def parse_report(page, today):
    if "</html>" not in page or re.search(r'rel=["\x27]next["\x27]', page):
        raise ValueError("Truncated or paginated report")
    heading, = re.findall(r"<h2>Latest update</h2>(.*?)<table>", page, re.S)
    date, = re.findall(r"^\s*<p>([^<]+)</p>", heading)
    updated = datetime.strptime(date.strip(), "%d %B %Y").date()
    summary, = re.findall(r"<h4[^>]*>(.*?)</h4>", heading, re.S)
    summary = clean(summary)
    sample, = re.findall(r"sample date: ([^)]+)\)", clean(heading), re.I)
    sampled = datetime.strptime(sample, "%A %d %B %Y").date()
    if not (sampled <= updated <= today and (today - updated).days <= 8 and (today - sampled).days <= 11):
        raise ValueError(f"Stale or inconsistent report updated {updated}, sampled {sampled}")
    if not summary or sampled.strftime("%A") != sample.split()[0]:
        raise ValueError("Missing summary or inconsistent sampling weekday")
    dates = re.findall(r"\b\d{1,2} [A-Za-z]+ \d{4}\b", summary)
    if dates and sampled not in [datetime.strptime(d, "%d %B %Y").date() for d in dates]:
        raise ValueError("Summary and table dates do not agree")
    report = page.split("<h2>Latest update</h2>")[1]
    count, = re.findall(r"Showing (\d+) water quality notices", report)
    table = report.split("<table>", 1)[1].split("</table>", 1)[0]
    headers = [clean(x) for x in re.findall(r"<th>(.*?)</th>", table, re.S)]
    if headers != ["Location", "Beach Status", "Comments"]:
        raise ValueError("Changed report columns")
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    records = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if not records or len(records) != int(count) or table.count("<tr") != len(records) + 1:
        raise ValueError("Incomplete notices or inconsistent map count")
    rows = []
    for record in records:
        cells = re.findall(r'<td headers="([^"]+)">(.*?)</td>', record, re.S)
        if record.count("<td") != 3 or [k for k, _ in cells] != [
                "view-title-table-column", "view-field-status-table-column", "view-field-comments-table-column"]:
            raise ValueError("Missing or reordered fields")
        site, label, comments = [clean(v) for _, v in cells]
        if not site or not label or not comments:
            raise ValueError("Missing location, beach status or comments")
        if "all areas are open" in summary.casefold() and label.casefold() != "open":
            raise ValueError("Conflicting summary and site notice")
        rows.append(dict(location=site, beach_status=label, comments=comments))
    if len({r["location"].casefold() for r in rows}) != len(rows):
        raise ValueError("Duplicate location")
    return updated, sampled, summary, rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--location", help="exact table location ignoring case")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    meta = provenance(URL, "National Capital Authority", licence=COPYRIGHT)
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.nca.gov.au"}, timeout=16, max_bytes=800000)
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        updated, sample, summary, rows = parse_report(page, now.astimezone(ZoneInfo("Australia/Sydney")).date())
        total = len(rows)
        if args.location is not None:
            rows = [r for r in rows if r["location"].casefold() == args.location.strip().casefold()]
            if not rows:
                raise InvalidInput("Unknown location. Omit --location to list reported sites.")
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify NCA report: {exc}", meta)
    meta.update(latest_data=updated.isoformat(), sample_date=sample.isoformat(), summary=summary,
                total=total, returned=len(rows), paging_complete=True, notice=NOTICE)
    return result_envelope(rows, meta)


def main(argv):
    result = lookup(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        print(f"National Capital Authority • {URL} • retrieved {meta['retrieved_at']}\n{COPYRIGHT}\n{NOTICE}")
        print(f"Sampled {meta['sample_date']} • updated {meta['latest_data']} • {meta['returned']} of {meta['total']}")
        print(meta["summary"])
        for r in result["results"]:
            print(r["location"], r["beach_status"], r["comments"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
