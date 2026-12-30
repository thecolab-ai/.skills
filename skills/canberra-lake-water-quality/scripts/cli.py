#!/usr/bin/env python3
"""Read the NCA weekly Lake Burley Griffin water quality table."""
import argparse
from collections import Counter
import unicodedata
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.nca.gov.au/environment/lake-burley-griffin/water-quality"
COPYRIGHT = "© Commonwealth of Australia 2014. Retain the notice at https://www.nca.gov.au/copyright"
NOTICE = ("Weekly NCA report for the stated sample date only. Conditions may have changed. "
          "No independent safety or closure check.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def same_request(url, final):
    requested, actual = urlsplit(url), urlsplit(final)
    return (actual.scheme == "https" and actual.netloc.lower() in {requested.netloc, requested.netloc + ":443"}
            and actual.path.rstrip("/") == requested.path.rstrip("/")
            and not actual.query)


def fetch_text(url, **opts):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **opts)
    if not same_request(url, final):
        raise ValueError("Redirect changed the requested page or search")
    return body.decode("utf-8")


def clean(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", cell)).split())


def parse_report(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "</html>" not in page or re.search(r'\brel\s*=\s*["\x27]?next\b', page, re.I):
        raise ValueError("Truncated or paginated report")
    heading, = re.findall(r"<h2>Latest update</h2>(.*?)<table>", page, re.S)
    date, = re.findall(r"^\s*<p>([^<]+)</p>", heading)
    updated = datetime.strptime(date.strip(), "%d %B %Y").date()
    summary, = re.findall(r"<h4[^>]*>(.*?)</h4>", heading, re.S)
    summary = clean(summary)
    sample, = re.findall(r"sample date: ([^)]+)\)", clean(heading), re.I)
    sampled = datetime.strptime(sample, "%A %d %B %Y").date()
    if not sampled <= updated <= today:
        raise ValueError(f"Inconsistent report updated {updated}, sampled {sampled}")
    if not summary or sampled.strftime("%A") != sample.split()[0]:
        raise ValueError("Missing summary or inconsistent sampling weekday")
    dates = re.findall(r"\b\d{1,2} [A-Za-z]+ \d{4}\b", summary)
    if dates and sampled not in [datetime.strptime(d, "%d %B %Y").date() for d in dates]:
        raise ValueError("Summary and table dates do not agree")
    report = page.split("<h2>Latest update</h2>")[1]
    count, = re.findall(r"Showing (\d+) water quality notices", report)
    table, end, _ = report.split("<table>", 1)[1].partition("</table>")
    if not end or "<table" in table:
        raise ValueError("Incomplete notices table")
    headers = [clean(x) for x in re.findall(r"<th>(.*?)</th>", table, re.S)]
    if headers != ["Location", "Beach Status", "Comments"]:
        raise ValueError("Changed report columns")
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    records = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
    if not records and (body.strip() or re.search(r"unavailable|unable to load|failed to load|view-title-table-column", report, re.I)):
        raise ValueError("Unverified empty report")
    if len(records) != int(count) or table.count("<tr") != len(records) + 1:
        raise ValueError("Incomplete notices or inconsistent map count")
    rows, skipped = [], []
    counts = Counter()
    for index, record in enumerate(records, 1):
        cells = re.findall(r"""<td\b[^>]*?\sheaders\s*=\s*["']([^"']+)["'][^>]*>(.*?)</td>""", record, re.S)
        name = next((clean(v) for k, v in cells if k == "view-title-table-column"), "")
        if name:
            counts[plain(name)] += 1
        if record.count("<td") != 3 or [k for k, _ in cells] != [
                "view-title-table-column", "view-field-status-table-column", "view-field-comments-table-column"]:
            skipped.append(name or f"row {index}")
            continue
        site, label, comments = [clean(v) for _, v in cells]
        if not site or not label:
            skipped.append(site or f"row {index}")
            continue
        rows.append(dict(location=site, beach_status=label, comments=comments or None))
    skipped.extend(r["location"] for r in rows if counts[plain(r["location"])] > 1)
    rows = [r for r in rows if counts[plain(r["location"])] == 1]
    if records and not rows:
        raise ValueError("No unique readable notices")
    return updated, sampled, summary, rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--location", help="exact location or whole words from a location")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    meta = provenance(URL, "National Capital Authority", licence=COPYRIGHT)
    try:
        args = parser.parse_args(argv)
        query = plain(args.location)
        if args.location is not None and not re.search(r"\w", query):
            raise InvalidInput("Provide a location name")
        page = fetch_text(URL, allowed_hosts={"www.nca.gov.au"}, timeout=16, max_bytes=800000)
        now = datetime.now(timezone.utc)
        meta["retrieved_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        today = now.astimezone(ZoneInfo("Australia/Sydney")).date()
        updated, sample, summary, rows, skipped = parse_report(page, today)
        notice = NOTICE
        if (today - updated).days > 8 or (today - sample).days > 11:
            notice += " Report is overdue and may be out of date."
        total = len(rows) + len(skipped)
        if not total:
            notice += " No notices listed. Water conditions unknown."
        unknown = [row["location"] for row in rows if row["comments"] is None]
        if skipped:
            notice += f" Skipped {len(skipped)} unreadable notices: " + ", ".join(skipped) + "."
        if unknown:
            notice += f" Comments unknown ({len(unknown)}): " + ", ".join(unknown) + "."
        meta.update(partial=bool(skipped or unknown), skipped_count=len(skipped), skipped=skipped,
                    unknown_comments=unknown, notice=notice)
        if query and total:
            exact = [r for r in rows if plain(r["location"]) == query]
            if not exact and any(plain(site) == query or re.fullmatch(r"row \d+", site) for site in skipped):
                raise ValueError("Cannot verify an exact location in this partial report. " + notice)
            pattern = re.compile(r"(?<!\w)" + re.escape(query) + r"(?!\w)")
            rows = exact or [r for r in rows if pattern.search(plain(r["location"]))]
            if rows and not exact:
                notice += " Partial name match. Check each full location."
                meta["notice"] = notice
            if not rows and skipped:
                raise ValueError("No verified match in partial report. " + notice)
            if not rows:
                raise InvalidInput("No readable match. Omit --location to list reported sites. " + notice)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Sydney timezone data unavailable", meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify NCA report: {exc}", meta)
    meta.update(latest_data=updated.isoformat(), sample_date=sample.isoformat(), summary=summary,
                total=total, returned=len(rows), paging_complete=True, notice=notice)
    return result_envelope(rows, meta)


def main(argv):
    result = lookup(argv)
    meta = result["meta"]
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        print(f"National Capital Authority • {URL} • retrieved {meta['retrieved_at']}\n{COPYRIGHT}\n{meta['notice']}")
        print(f"Sampled {meta['sample_date']} • updated {meta['latest_data']} • {meta['returned']} of {meta['total']}")
        print(meta["summary"])
        for r in result["results"]:
            print(r["location"], r["beach_status"], r["comments"] or "Comments unknown", sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
