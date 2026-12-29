#!/usr/bin/env python3
"""Read sitting weeks and hearings from the ACT Assembly calendar."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import html
from html.parser import HTMLParser
import json
from urllib.parse import urlsplit
from pathlib import Path
import re
import sys
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.parliament.act.gov.au"
URL = "https://" + HOST + "/parliamentary-business/calendar"
OWNER = "ACT Legislative Assembly"
LICENCE = "© ACT Legislative Assembly. CC BY-NC-ND 4.0 with exceptions."
ZONE = "Australia/Sydney"
HIDDEN = re.compile(r"<(?:template|s|strike|del|noscript)\b|\bhidden\b|line-through|display\s*:\s*none|"
                    r"visibility\s*:\s*collapse|\b(?:row|col)span\b|\ufffd", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


PAGING = re.compile(
    r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?next(?:\s|["'])|next(?=[\s>]))"""
    r"""|<a\b[^>]*\bhref\s*=\s*["']?[^"'<>\s]*(?:\?|&(?:amp;)?)page=\d+"""
    r"""|>\s*Load more""", re.I,
)


def fetch_text(url, max_bytes):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=max_bytes,
                                        expect_json=False)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested page or query")
    return body.decode("utf-8")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def plain(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


class Containers(HTMLParser):
    """Track enclosing blocks up to the heading, including the outer alert."""

    def __init__(self):
        super().__init__()
        self.stack = []

    def handle_starttag(self, tag, attrs):
        if tag in {"div", "section", "main", "article", "aside", "span", "del", "s", "strike"}:
            self.stack.append((tag, self.get_starttag_text()))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


def hidden_parent(before):
    containers = Containers()
    containers.feed(before)
    return any(HIDDEN.search(tag) for _, tag in containers.stack)


def source(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template|noscript)\b.*?</\1>", "", page, flags=re.S | re.I)
    require(page.count("</html>") == 1 and "<h1>Sitting calendar</h1>" in page
            and not PAGING.search(page), "Incomplete calendar page")
    year, = re.findall(r"<h2\b[^>]*>([0-9]{4})</h2>", page)
    printed, = re.findall(r"Published ([0-9]{1,2} [A-Za-z]+ [0-9]{4})</div>", page)
    published = datetime.strptime(printed, "%d %B %Y").date()
    require(published <= today and int(year) in (published.year, published.year + 1), "Unexpected publication date")
    anchor, = re.findall(r'<a\b[^>]*href="[^"]+\.ics"[^>]*>.*?</a>', page, re.S)
    url, = re.findall(r'href="([^"]+)"', anchor)
    opening = anchor.split(">", 1)[0]
    require(not hidden_parent(page.split(anchor)[0]) and not HIDDEN.search(opening)
            and year + " calendar file (ICS" in plain(anchor)
            and re.fullmatch(r"https://www\.parliament\.act\.gov\.au/__data/assets/file/[0-9]+/[0-9]+/"
                             + year + r"-sitting-calendar[-a-zA-Z0-9.]*\.ics", url), "Unverified calendar link")
    weeks = set(re.findall(r"Sitting week ([0-9]+)</li>", page))
    require(weeks, "No published sitting week list")
    return int(year), published, url, weeks


def event(block, year, now):
    fields = {}
    for line in block.strip().splitlines():
        key, _, value = line.partition(":")
        require(value.strip() and key not in fields and "\ufffd" not in value, "Repeated or unreadable field")
        fields[key] = value.strip()
    require(set(fields) == {"UID", "DTSTAMP", "DTSTART;VALUE=DATE", "DTEND;VALUE=DATE",
                            "SUMMARY", "DESCRIPTION", "LOCATION", "URL"} and fields["URL"] == URL,
            "Unexpected or missing calendar fields")
    stamp = fields["DTSTAMP"]
    require(re.fullmatch(r"[0-9]{8}T[0-9]{6}Z", stamp), "Bad event timestamp")
    updated = datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    require(updated <= now, "Future timestamp")

    def day(key):
        value = fields[key + ";VALUE=DATE"]
        require(re.fullmatch("[0-9]{8}", value), "Expected all-day date")
        return datetime.strptime(value, "%Y%m%d").date()

    start = day("DTSTART")
    end = day("DTEND") - timedelta(days=1)
    require(start.year == end.year == year and start <= end and (end-start).days < 7, "Unexpected date range")
    summary, description = fields["SUMMARY"], fields["DESCRIPTION"]
    sitting = re.fullmatch(r"ACT Sitting week ([1-9][0-9]*)", summary)
    require((sitting and description == summary[4:]) or
            (summary in ("ACT Annual Reports Hearings", "ACT Budget Estimates Hearings")
             and description.startswith(summary[4:])), "Unverified event description")
    return fields["UID"], dict(summary=summary, description=description, location=fields["LOCATION"],
                               start=start.isoformat(), end=end.isoformat(), dtstamp=stamp,
                               sitting_week=int(sitting[1]) if sitting else None)


def parse(raw, year, weeks, now):
    # Unfold iCalendar continuation lines before examining properties or IDs.
    raw = re.sub(r"\n[ \t]", "", raw.replace("\r\n", "\n")).strip()
    require(raw.startswith("BEGIN:VCALENDAR\nVERSION:2.0\n") and raw.endswith("\nEND:VCALENDAR")
            and raw.count("BEGIN:VCALENDAR") == 1 and raw.count("END:VCALENDAR") == 1, "Incomplete calendar")
    pattern = re.compile(r"^BEGIN:VEVENT\n(.*?)^END:VEVENT$", re.S | re.M)
    blocks = pattern.findall(raw)
    outside = pattern.sub("", raw).splitlines()[2:-1]
    require(len(blocks) == raw.count("BEGIN:VEVENT") == raw.count("END:VEVENT")
            and all(not line or line == "CALSCALE:GREGORIAN" or line.startswith("PRODID:")
                    for line in outside), "Incomplete or unexpected calendar entries")
    parsed, skipped, warnings = [], [], []
    for pos, block in enumerate(blocks, 1):
        try:
            uid, row = event(block, year, now)
            parsed.append((pos, uid, row))
        except (ValueError, OverflowError) as exc:
            skipped.append(dict(event=pos, reason=str(exc)))
    # Even a rejected revision (e.g. STATUS:CANCELLED) conflicts with an
    # otherwise readable event carrying the same ID.
    counts = Counter(line[4:].strip() for block in blocks for line in block.splitlines()
                     if line.upper().startswith("UID:"))
    rows = []
    for pos, uid, row in parsed:
        if counts[uid] == 1:
            rows.append(row)
        else:
            skipped.append(dict(event=pos, reason="Repeated event ID"))
    require(rows, "No readable events")
    if {str(r["sitting_week"]) for r in rows if r["sitting_week"]} != weeks:
        warnings.append("File sitting weeks differ from the index. Check the original calendar.")
    if year < now.year:
        warnings.append("Past calendar year. Use only as a historical schedule.")
    return rows, skipped, warnings


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", type=int, choices=range(1, 13), help="month in the published year")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        now = datetime.now(ZoneInfo(ZONE))
        page = fetch_text(URL, 700_000)
        year, published, link, weeks = source(page, now.date())
        time.sleep(20)
        raw = fetch_text(link, 300_000)
        rows, skipped, warnings = parse(raw, year, weeks, now)
        results = [r for r in rows if not args.month or int(r["start"][5:7]) <= args.month <= int(r["end"][5:7])]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=published.isoformat())
        meta.update(calendar_url=link, year=year, month=args.month, total=len(rows)+len(skipped),
                    returned=len(results), skipped=skipped, warnings=warnings, skipped_count=len(skipped),
                    partial=bool(skipped or warnings), paging_complete=True, time_zone=ZONE,
                    note="Scheduled dates inclusive in Canberra. Times and actual meetings unknown.")
        if not results:
            return error_envelope(6 if meta["partial"] else 2, "No matching verified events", meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Canberra time zone data"
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify calendar: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], file=sys.stderr)
    else:
        print(LICENCE, URL, "dated", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "events.", m["calendar_url"], m["note"])
        for warning in m["warnings"]:
            print("Warning:", warning)
        for skip in m["skipped"]:
            print("Partial, skipped", skip)
        for row in data["results"]:
            print(row["start"], row["end"], row["summary"], row["description"], row["location"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
