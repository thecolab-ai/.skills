#!/usr/bin/env python3
"""List upcoming RBA Monetary Policy Board events in Sydney time."""
import argparse
import html
import json
import re
import sys
from pathlib import Path
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope


BASE = "https://www.rba.gov.au/coming-up/"
OWNER = "Reserve Bank of Australia"
TERMS = "RBA copyright notice https://www.rba.gov.au/copyright/"
ZONE = "Australia/Sydney"
KINDS = {
    "Monetary Policy Board Meeting": "meeting",
    "Monetary Policy Decision Statement": "decision",
    "Monetary Policy Decision": "conference",
}
MINUTES = r"Minutes of the [A-Z][a-z]+ 20[0-9]{2} Monetary Policy Board Meeting"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", text)).split())


def event_times(article, kind, now):
    stamps = re.findall(r'<time\b[^>]* datetime="([^"]+)">(.*?)</time>', article, re.S)
    if len(stamps) != article.count("<time"):
        raise ValueError("Missing datetime")
    if kind == "meeting":
        start, end = [date.fromisoformat(value) for value, _ in stamps]
        for day, (_, label) in zip((start, end), stamps):
            if clean(label) != day.strftime("%d %B %Y").lstrip("0"):
                raise ValueError("Meeting date mismatch")
        if start > end:
            raise ValueError("Reversed meeting")
        if end >= now.date():
            return dict(start_date=start.isoformat(), end_date=end.isoformat())
    else:
        (stamp, label), = stamps
        when = datetime.fromisoformat(stamp)
        if when.tzinfo is None or when.astimezone(now.tzinfo).utcoffset() != when.utcoffset():
            raise ValueError("Missing or incorrect Sydney time offset")
        display = when.strftime("%d %B %Y").lstrip("0") + " " + when.strftime("%I.%M %p").lower().lstrip("0")
        if clean(label) != display + " " + when.astimezone(now.tzinfo).tzname():
            raise ValueError("Published date or time differs from timestamp")
        if when >= now:
            return dict(scheduled_at=stamp)
    return None


def parse_calendar(page, now):
    articles = re.findall(r"<article\b.*?</article>", page, re.S)
    if (not articles or page.count("<article") != len(articles) or 'rel="next"' in page
            or '<h1 class="page-title">Coming Up</h1>' not in page or '<footer class="global-footer">' not in page):
        raise ValueError("Incomplete, paged or changed calendar")
    events = []
    seen = set()
    for article in articles:
        title, = re.findall(r'<h4 class="heading" itemprop="headline">(.*?)</h4>', article, re.S)
        title = clean(title)
        kind = "minutes" if re.fullmatch(MINUTES, title) else KINDS.get(title)
        board = "event-category-monetary-policy-board" in article
        if not board and not kind:
            continue
        if not board or not kind or (kind == "conference" and "Media conference" not in article):
            raise ValueError("Changed RBA policy event or category")
        timing = event_times(article, kind, now)
        if timing:
            key = (kind, timing.get("start_date", timing.get("scheduled_at"))[:10])
            if key in seen:
                raise ValueError("Duplicate event")
            seen.add(key)
            events.append(dict(kind=kind, title=title, **timing))
    if not events:
        raise ValueError("No current or upcoming policy events published")
    for row in events:
        if row["kind"] == "meeting" and row["end_date"] > now.date().isoformat() and ("decision", row["end_date"]) not in seen:
            raise ValueError("No corresponding decision scheduled for meeting")
    return sorted(events, key=lambda row: row.get("start_date", row.get("scheduled_at")))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", choices=["all", *KINDS.values(), "minutes"])
    parser.add_argument("--limit", type=int, help="first 1 to 50 matching events, default all")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.limit is not None and not 1 <= args.limit <= 50:
            raise InputError("Limit must be between 1 and 50")
        page = nzfetch.fetch_text(BASE, allowed_hosts={"www.rba.gov.au"}, timeout=12, max_bytes=1_000_000)
        now = datetime.now(ZoneInfo(ZONE))
        rows = parse_calendar(page, now)
        matches = [r for r in rows if args.kind in ("all", r["kind"])]
        if not matches:
            raise ValueError(f"No upcoming {args.kind} listed")
        results = matches[:args.limit]
        latest = max(r.get("end_date", r.get("scheduled_at"))[:10] for r in rows)
        return result_envelope(results, {**provenance(BASE, OWNER, licence=TERMS), "latest_data": latest,
                                         "timezone": ZONE, "total": len(matches), "returned": len(results),
                                         "complete": len(matches) == len(results)})
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(BASE, OWNER, licence=TERMS),
                              retry_after=exc.retry_after)
    except ZoneInfoNotFoundError:
        code, message = 3, "Sydney time zone data unavailable"
    except ValueError as exc:
        code, message = 6, f"Cannot verify RBA schedule: {exc}"
    return error_envelope(code, message, provenance(BASE, OWNER, licence=TERMS))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("RBA schedule | {timezone} | {returned} of {total} | calendar through {latest_data}".format(**info))
        for row in data["results"]:
            when = row.get("scheduled_at") or "{start_date} to {end_date}".format(**row)
            print(when, row["kind"], "|", row["title"])
        print("{source_url} | retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
