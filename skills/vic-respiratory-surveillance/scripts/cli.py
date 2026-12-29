#!/usr/bin/env python3
"""Read the latest Victorian respiratory surveillance notification counts."""
import argparse
from datetime import datetime, timedelta
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.health.vic.gov.au"
PAGE = f"https://{HOST}/infectious-diseases/victorian-respiratory-surveillance-report"
OWNER = "Victorian Department of Health"
LICENCE = "State of Victoria copyright. Limited copying under the Copyright Act 1968 (Cth)."
TITLE = "Victorian respiratory surveillance report"
DATE = r"\d{1,2} [A-Za-z]+ \d{4}"
SERIES = ("COVID-19", "influenza (overall)", "influenza A", "influenza B", "RSV")
CASE = re.compile(
    r"There were (\d{1,3}(?:,\d{3})+|\d+) (?:notified (COVID-19|RSV) cases|"
    r"cases of (influenza (?:A|B|\(overall\))) notified) "
    rf"(last week|two weeks ago) ({DATE}) to ({DATE})\b"
)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def date_of(value):
    for fmt in ("%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Unrecognised date {value}")


class Reports(HTMLParser):
    def __init__(self):
        super().__init__()
        self.files = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        attrs = dict(attrs)
        label = attrs.get("aria-label") or ""
        path = attrs.get("href") or ""
        if not (label.lower().startswith(TITLE.lower()) or
                "victorian-respiratory-surveillance-report-" in path):
            return
        match = re.match(rf"{TITLE} - ({DATE}) File type: (Word|PDF)\.", label, re.I)
        if not match or not re.fullmatch(r"/sites/default/files/[0-9-]+/[\w.-]+\.(docx|pdf)", path):
            raise ValueError("Report link or label changed.")
        self.files.append((date_of(match[1]), path))


def latest(page, today):
    listing = Reports()
    listing.feed(page)
    if not listing.files:
        raise ValueError("No dated surveillance reports found.")
    published = max(d for d, _ in listing.files)
    links = {path for d, path in listing.files if d == published and path.endswith(".docx")}
    if len(links) != 1:
        raise ValueError(f"No unique Word report for latest release {published}.")
    if (today - published).days < -2:
        raise ValueError(f"Report date {published} is too far in the future.")
    return published, f"https://{HOST}" + links.pop()


def parse_report(body, published):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        if archive.getinfo("word/document.xml").file_size > 4_000_000:
            raise ValueError("Unexpected report size.")
        doc = ET.fromstring(archive.read("word/document.xml"))
    lines = []
    for p in doc.findall(".//{*}p"):
        if p.find(".//{*}txbxContent") is not None:
            continue  # process the nested paragraphs individually
        line = " ".join("".join(t.text or "" for t in p.findall(".//{*}t")).split())
        if line:
            lines.append(line)
    text = " ".join(lines)
    titles = re.findall(rf"{TITLE}\s*({DATE})", text, re.I)
    if not titles or {date_of(t) for t in titles} != {published}:
        raise ValueError("Report title date differs from listing.")
    dates = set(re.findall(rf"Data are presented as at ({DATE}) for the week ending ({DATE})", text))
    if len(dates) != 1:
        raise ValueError("Missing or conflicting surveillance period.")
    as_at, end = map(date_of, dates.pop())
    if end.weekday() != 5 or not end <= as_at <= published or (published - end).days > 14:
        raise ValueError("Inconsistent report dates.")
    levels = {}
    for disease in ("COVID-19", "Influenza", "RSV"):
        prefix = f"{disease} activity is "
        matches = {line[len(prefix):].rstrip(" .!").casefold() for line in lines if line.startswith(prefix)}
        level = matches.pop() if len(matches) == 1 else ""
        levels[disease] = level if re.fullmatch(
            r"(?:very )?(?:low|moderate|high)(?:[-–](?:low|moderate|high))?", level) else None
    coverage = ["Laboratory notifications only. Counts may be revised."]
    for disease in ("Influenza", "RSV"):
        shares = set(re.findall(
            rf"{disease} notifications presented in this report are reported from a subset "
            rf"of laboratories in Victoria, generally comprising around (\d{{1,3}}(?:\.\d+)?)% "
            rf"of total {disease} notifications", text, re.I))
        if len(shares) == 1 and 0 < float(share := shares.pop()) <= 100:
            coverage.append(f"{disease}: about {share}% of notifications from a subset of labs.")
        else:
            coverage.append(f"Warning: {disease} laboratory coverage unknown.")
    counts = {}
    for number, virus, flu, week, start, finish in CASE.findall(text):
        expected = end if week == "last week" else end - timedelta(days=7)
        if date_of(finish) != expected or date_of(start) != expected - timedelta(days=6):
            raise ValueError("Case dates disagree with the report week.")
        key = (virus or flu, expected)
        count = int(number.replace(",", ""))
        if counts.setdefault(key, count) != count:
            raise ValueError("Conflicting case counts in report.")
    if len(counts) != 2 * len(SERIES):
        raise ValueError("Incomplete notification counts for the two report weeks.")
    records = []
    for series in SERIES:
        disease = "Influenza" if series.startswith("influenza") else series
        records.append({
            "series": series, "disease": disease, "disease_activity": levels[disease],
            "week_ending": end.isoformat(), "notified_cases": counts[series, end],
            "previous_week_ending": (end - timedelta(days=7)).isoformat(),
            "previous_notified_cases": counts[series, end - timedelta(days=7)],
        })
    return records, as_at, end, " ".join(coverage)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    meta = provenance(PAGE, OWNER, licence=LICENCE)
    try:
        parser.parse_args(argv)
    except ValueError as exc:
        return error_envelope(2, str(exc), meta)
    try:
        today = datetime.now(ZoneInfo("Australia/Melbourne")).date()
        page = nzfetch.fetch_text(PAGE, timeout=10, allowed_hosts=[HOST], max_bytes=2_000_000, same_page=True)
        published, url = latest(page, today)
        meta.update(source_url=url, published=published.isoformat(), listing=PAGE)
        time.sleep(10)  # Site crawl delay between listing and report.
        body, _, _ = nzfetch.fetch_bytes(url, timeout=15, allowed_hosts=[HOST], max_bytes=8_000_000, same_page=True)
        records, as_at, end, coverage = parse_report(body, published)
        if as_at > today:
            raise ValueError("Future data cut-off.")
        age = (today - published).days
        if age < 0:
            meta["warning"] = "Printed report date is ahead of today. Use the data cut-off and week endings."
        elif age > 21:
            meta["warning"] = f"Latest listed report is {age} days old. Current activity unknown."
        unknown = sorted({r["disease"] for r in records if r["disease_activity"] is None})
        if unknown:
            meta["warning"] = (meta.get("warning", "") + f" Activity level unknown for {', '.join(unknown)}.").strip()
        meta.update(provenance(url, OWNER, licence=LICENCE, latest_data=end.isoformat()),
                    data_as_at=as_at.isoformat(), series_count=len(records), paging_complete=True,
                    coverage=coverage)
        return result_envelope(records, meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Melbourne time zone data.", meta)
    except nzfetch.Blocked as exc:
        return error_envelope(4, f"network error: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        return error_envelope(5, f"network error: {exc}", meta)
    except (ValueError, KeyError, ET.ParseError, OSError, RuntimeError, zipfile.BadZipFile) as exc:
        return error_envelope(6, f"Cannot verify respiratory report: {exc}", meta)


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], file=sys.stderr)
    else:
        first = data["results"][0]
        print(f"{OWNER} | report date {meta['published']} | data as at {meta['data_as_at']}")
        if "warning" in meta:
            print(meta["warning"])
        print(meta["coverage"])
        print(f"Series (all {meta['series_count']})   Weeks ending {first['previous_week_ending']} → "
              f"{first['week_ending']} | Disease activity")
        for r in data["results"]:
            print(f"{r['series']:<23} {r['previous_notified_cases']:>10,} → {r['notified_cases']:>10,}"
                  f" | {r['disease']}: {r['disease_activity'] or 'unknown'}")
        print(meta["source_url"], meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
