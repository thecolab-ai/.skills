#!/usr/bin/env python3
"""Read the latest GrainCorp harvest update's up-country grain receivals."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.graincorp.com.au"
INDEX = f"https://{HOST}/category/harvest-updates/"
OWNER = "GrainCorp"
RIGHTS = "GrainCorp terms of use, no open licence identified"
REGIONS = ("Queensland", "New South Wales", "Victoria", "Total grain receivals")
NOTE = "GrainCorp up-country sites only. Reporting intervals can vary. The published total includes the states."


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], max_bytes=900_000, timeout=16)
    target = urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower().removesuffix(":443") != HOST or target.query
            or target.path.removesuffix("/") != urlsplit(url).path.removesuffix("/")):
        raise ValueError("Redirected to a different harvest index or report")
    return body.decode("utf-8", "replace")


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def without_comments(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "<!--" in page:
        raise ValueError("Unclosed HTML comment")
    return page


def latest(page, today):
    page = without_comments(page)
    if ('<h1 class="entry-title">Harvest Updates</h1>' not in page or "</html>" not in page
            or f'<link rel="canonical" href="{INDEX}"' not in page):
        raise ValueError("Unexpected harvest index")
    articles = re.findall(r'<article [^>]*class="harvest-post-item"[^>]*>(.*?)</article>', page, re.S)
    if not articles or len(articles) != page.count("<article"):
        raise ValueError("Missing or incomplete report list")
    first = articles[0]
    (url, title), = re.findall(r'<div class="post-content">\s*<a href="([^"]+)">\s*'
                               r'<h2 class="entry-title">(.*?)</h2>', first, re.S)
    stamp, = re.findall(r"^Harvest Update [–-] (.+)$", clean(title))
    date = datetime.strptime(stamp, "%d %B %Y").date()
    if date > today or url != f"https://{HOST}/harvest-update-{date.day}-{date.strftime('%B').lower()}-{date.year}/":
        raise ValueError("Future or inconsistent report date")
    seasons = re.findall(r'>(20[0-9]{2}-[0-9]{2}) season</a>', first)
    year = date.year if date.month >= 10 else date.year-1
    season = f"{year}-{(year+1)%100:02d}"
    if seasons != [season]:
        raise ValueError("Unverified reporting season")
    for article in articles[1:]:
        for other in re.findall(r"Harvest Update [–-] ([0-9]{1,2} [A-Za-z]+ [0-9]{4})", clean(article)):
            if datetime.strptime(other, "%d %B %Y").date() >= date:
                raise ValueError("Unclear most recent report")
    return url, date, season


def tonnes(text):
    if not re.fullmatch(r"0|[1-9][0-9]*|[1-9][0-9]{0,2}(?:,[0-9]{3})+", text):
        raise ValueError("Unexpected tonnage")
    return int(text.replace(",", ""))


def unreadable(raw):
    return re.search(r"<(?:del|strike|s)\b|line-through|display\s*:\s*none|\bhidden\b|(?:col|row)span\s*=|\ufffd", raw, re.I)


def receivals(page, url, date, season):
    page = without_comments(page)
    if ("</html>" not in page or f'<link rel="canonical" href="{url}"' not in page or
            re.search(r"""rel=['"]next""", page, re.I)):
        raise ValueError("Wrong or incomplete report")
    heading, = re.findall(r'<h2\b[^>]*>Grain receivals.*?</h2>', page, re.S)
    expected = f"Grain receivals (tonnes) at GrainCorp up-country sites as at {date.day} {date:%B %Y}"
    if unreadable(heading) or clean(heading) != expected:
        raise ValueError("Unconfirmed unit, scope or date")
    note, = [p for p in re.findall(r"<p\b[^>]*>.*?</p>", page, re.S) if 'id="_ftn1"' in p]
    exclusion = f"Excludes winter crop receivals prior to 1 October {season[:4]} and direct-to-port receivals."
    if unreadable(note) or clean(note) != "[1] " + exclusion:
        raise ValueError("Changed exclusions")
    (opening, table), = re.findall(r"(<table\b[^>]*>)(.*?)</table>", page, re.S)
    sections = re.findall(r"<(?:thead|tbody|tfoot|colgroup|col)\b[^>]*>", table, re.I)
    if unreadable(opening) or any(unreadable(tag) for tag in sections):
        raise ValueError("Hidden receivals table")
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    if not rows or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>"):
        raise ValueError("Incomplete table")
    header, *body = rows
    columns = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", header, re.S)]
    if unreadable(header) or columns != ["", "Since last report", "Total [1]"] or header.count("<td") != 3:
        raise ValueError("Unexpected receivals columns")
    results, skipped = [], []
    labels = []
    for n, raw in enumerate(body, 1):
        parts = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", raw, re.S)]
        label = parts[0] if parts else None
        labels.append(label)
        try:
            if (label not in REGIONS or raw.count("<td") != 3 or len(parts) != 3 or
                    unreadable(raw)):
                raise ValueError("Unverified receivals row")
            results.append(dict(row=n, region=label, since_last_report_tonnes=tonnes(parts[1]),
                                season_total_tonnes=tonnes(parts[2])))
        except ValueError:
            skipped.append(dict(row=n, region=label, reason="Invalid row"))
    counts = Counter(labels)
    for r in results:
        if counts[r["region"]] > 1:
            skipped.append(dict(row=r["row"], region=r["region"], reason="Repeated region"))
    verified = [r for r in results if counts[r["region"]] == 1]
    if not verified:
        raise ValueError("No verifiable receivals")
    missing = [k for k in REGIONS if not counts[k]]
    mismatch = []
    if len(verified) == len(REGIONS):
        for key in ("since_last_report_tonnes", "season_total_tonnes"):
            values = {r["region"]: r[key] for r in verified}
            if values.pop(REGIONS[-1]) != sum(values.values()):
                mismatch.append(key)
    return verified, dict(total=len(body), returned=len(verified), skipped_count=len(skipped), skipped=skipped,
                          missing_regions=missing, inconsistent_totals=mismatch, exclusions=exclusion,
                          partial=bool(skipped or missing or mismatch), paging_complete=True, note=NOTE)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    meta = provenance(INDEX, OWNER, licence=RIGHTS)
    try:
        parser.parse_args(argv)
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        page = fetch(INDEX)
        url, date, season = latest(page, today)
        meta = provenance(url, OWNER, licence=RIGHTS, latest_data=date.isoformat())
        report = fetch(url)
        rows, details = receivals(report, url, date, season)
        meta.update(**details, season=season, stale=(today-date).days > 14, index_url=INDEX)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify GrainCorp harvest update: {exc}", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(m["season"], "as at", m["latest_data"], "STALE (over 14 days)" if m["stale"] else "")
        print(m["note"], m["exclusions"])
        print(m["returned"], "of", m["total"], "source rows")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"], "missing", m["missing_regions"],
                  "inconsistent totals", m["inconsistent_totals"])
        print("Region | Since last report (t) | Season total (t)")
        for r in doc["results"]:
            print(r["region"], r["since_last_report_tonnes"], r["season_total_tonnes"], sep=" | ")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
