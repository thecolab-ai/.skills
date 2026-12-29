#!/usr/bin/env python3
"""Read the NSW Electoral Commission's 2027 state election key dates."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "elections.nsw.gov.au"
URL = "https://" + HOST + "/elections/state-elections"
PAGE = URL + "/2027-nsw-state-election"
OWNER = "NSW Electoral Commission"
LICENCE = "© State of New South Wales through the NSW Electoral Commission. CC BY 4.0 with exceptions. Selected and reformatted."
TITLE = "2027 NSW State election"
NOTE = ("Published NSW dates and times, no zone specified on the timeline. Keep expected and estimated dates"
        " provisional. Check the Commission page for updates.")
DAY = re.compile(r'<li class="timeline-list-event (?:timeline-list-event-secondary)?">\s*'
                 r'<h4 class="timeline-list-event-heading">([^<]+)</h4>\s*'
                 r'<div class="timeline-list-event-details">\s*<ul>(.*?)</ul>\s*</div>\s*</li>', re.S)
EVENT = re.compile(r"<li>([^<>]+)</li>")
TIME = r"(?:(?:[1-9]|1[012])(?::[0-5]\d)?(?:am|pm)|12 noon)"
TIMED = re.compile(TIME + "(?: – " + TIME + r")?: \S.*")


def read_page(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if final.partition("#")[0].rstrip("/") != url.rstrip("/"):
        raise ValueError("Unexpected source redirect")
    return body.decode("utf-8")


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


def parse_day(raw):
    match = DAY.fullmatch(raw.strip())
    if not match:
        raise ValueError("Missing or altered heading or event list")
    label, events = match.groups()
    day = datetime.strptime(label, "%A, %d %B %Y").date()
    if day.year not in (2026, 2027) or not label.startswith(day.strftime("%A,")):
        raise ValueError("Weekday or year mismatch")
    if EVENT.sub("", events).strip():
        raise ValueError("Unrecognised or withdrawn entry")
    items = [" ".join(unescape(item).split()) for item in EVENT.findall(events)]
    if not items or len(set(items)) != len(items):
        raise ValueError("Missing or repeated entry")
    for item in items:
        if not item or "\ufffd" in item or ((":" in item or not item[0].isalpha()) and not TIMED.fullmatch(item)):
            raise ValueError("Incomplete event or time")
        if item.endswith(": Election day") and " – " not in item:
            raise ValueError("Incomplete election day hours")
    return dict(date=day.isoformat(), label=label, events=items)


def sydney_today(now):
    return now.astimezone(ZoneInfo("Australia/Sydney")).date()


def parse(page, today):
    page = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", page, flags=re.S)
    if (re.findall(r"<h1\b[^>]*>([^<]+)</h1>", page) != [TITLE] or "</html>" not in page
            or re.search(r"""\brel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'>/])""", page, re.I)):
        raise ValueError("Wrong election or incomplete timeline")
    stamp, = re.findall(r"<p>Last updated ([^<]+)</p>", page)
    updated = datetime.strptime(stamp, "%d %B %Y at %I:%M %p")
    if updated.year not in (2026, 2027) or updated.date() > today:
        raise ValueError("Wrong year or future update")
    timeline, = re.findall(r'<ol class="timeline-list">(.*?)</ol>', page, re.S)
    blocks = re.split(r'(?=<li class="timeline-list-event )', timeline)
    if len(blocks) < 2 or blocks[0].strip() or timeline.count("<h4") > len(blocks) - 1:
        raise ValueError("Changed timeline layout")
    parsed, skipped = [], []
    for pos, part in enumerate(blocks[1:], 1):
        try:
            parsed.append((pos, parse_day(part)))
        except ValueError as exc:
            heading = re.search(r"<h4\b[^>]*>([^<]+)</h4>", part)
            skipped.append(dict(position=pos, label=unescape(heading[1]).strip() if heading else None,
                                reason=str(exc)))
    dates = Counter(row["date"] for _, row in parsed)
    rows = []
    for pos, row in parsed:
        if dates[row["date"]] > 1:
            skipped.append(dict(position=pos, reason="Repeated date", date=row["date"]))
        else:
            rows.append(row)
    if not rows or rows != sorted(rows, key=lambda x: x["date"]):
        raise ValueError("No verifiable chronological timeline")
    warnings = []
    if not any(item.endswith(": Election day") for row in rows for item in row["events"]):
        warnings.append("Election day hours missing")
    if today.isoformat() > rows[-1]["date"]:
        warnings.append("Historical schedule. All listed dates have passed.")
    return stamp, updated.date().isoformat(), rows, skipped, warnings


def lookup(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--contains", help="Event text, printed date or YYYY-MM-DD")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.contains)
        if args.contains is not None and not term:
            raise Invalid("Supply event text or a date, or omit --contains")
        page = read_page(PAGE, allowed_hosts={HOST}, timeout=16, max_bytes=600_000)
        stamp, modified, rows, skipped, warnings = parse(page, today or sydney_today(datetime.now(timezone.utc)))
        # A query for 3 March must not match the heading for 13 March.
        heading = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)")
        matches = [r for r in rows if term == plain(r["date"]) or heading.search(plain(r["label"]))
                   or any(term in plain(item) for item in r["events"])]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=modified)
        meta.update(title=TITLE, page_updated=stamp, note=NOTE, licence_url="https://creativecommons.org/licenses/by/4.0/",
                    total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                    partial=bool(skipped or warnings), skipped=skipped, skipped_count=len(skipped), warnings=warnings)
        if not matches:
            if skipped:
                return error_envelope(6, "Cannot verify the search on an incomplete timeline", meta)
            return error_envelope(6 if meta["partial"] else 2, "No matching date or event in the readable timeline", meta)
        return result_envelope(matches, meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone data", provenance(URL, OWNER))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify election dates: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(TITLE, URL, "updated", m["page_updated"], "retrieved", m["retrieved_at"])
        print(LICENCE, m["licence_url"])
        print(m["returned"], "of", m["total"], "dates.", NOTE)
        if m["partial"]:
            print("Partial.", m["warnings"], "Skipped", m["skipped"])
        for row in data["results"]:
            print(row["label"])
            for item in row["events"]:
                print(" ", item)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
