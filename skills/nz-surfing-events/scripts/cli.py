#!/usr/bin/env python3
"""Read the main Surfing New Zealand competition calendar."""
import argparse
import unicodedata
import calendar
import html
import json
import re
import sys
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

URL = "https://surfingnz.co.nz/events-page/event-enter-calendar/"
OWNER = "Surfing New Zealand"
NOTE = ("Main calendar only. Dates depend on permits and may change. Past and postponed "
        "listings included. Additional events, venue changes and actual running status unknown.")
MONTHS = {label: n for names in (calendar.month_name, calendar.month_abbr)
          for n, label in enumerate(names) if n}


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


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", "", text)).split())


class EventLink(HTMLParser):
    """Keep the first on-site anchor in a monthly entry."""
    url = None

    def handle_starttag(self, tag, attrs):
        if tag != "a" or self.url:
            return
        href = dict(attrs).get("href") or ""
        if re.fullmatch(r"(?:https://surfingnz\.co\.nz)?/[a-zA-Z0-9_][a-zA-Z0-9_/-]*", href):
            self.url = urljoin(URL, href)


def listing(line, year, month):
    match = re.fullmatch(r"(\d{1,2})(?: ([A-Za-z]+))?\s*[-–]\s*(\d{1,2})(?: ([A-Za-z]+))?(?:, | – )(.+)", line)
    if not match:
        raise ValueError("Unexpected event date or description")
    a, first_month, b, last_month, description = match.groups()
    if ((first_month and MONTHS.get(first_month) != month)
            or (last_month and not first_month and MONTHS.get(last_month) != month)):
        raise ValueError("Conflicting event month")
    start = date(year, month, int(a))
    end = date(year, MONTHS.get(last_month, 0) if last_month else month, int(b))
    if end < start or not description.strip():
        raise ValueError("Invalid event span")
    return dict(start_date=start.isoformat(), end_date=end.isoformat(), listing=description)


def parse(page, today):
    if (f'rel="canonical" href="{URL}"' not in page or "</html>" not in page or "\ufffd" in page
            or re.search(r"""rel=['"]next|page-numbers""", page)):
        raise ValueError("Incomplete or unexpected calendar page")
    section, = re.findall(r'<div class="post-entry">\s*(.*?)<p>\*All dates subject to event permits and subject to change</p>',
                          page, re.S)
    blocks = re.findall(r"<p>(.*?)</p>", section, re.S)
    if re.sub(r"<p>.*?</p>", "", section, flags=re.S).strip() or len(blocks) < 3:
        raise ValueError("Unrecognised calendar structure")
    header = re.fullmatch(r"(\d{4}) SNZ Event Calendar \(Updated (.+)\)", clean(blocks[0]))
    if not header or not clean(blocks[1]).startswith("How to enter:"):
        raise ValueError("Missing calendar edition")
    season = int(header[1])
    updated = datetime.strptime(header[2], "%d %B %Y").date()
    if updated > today or updated.year not in (season - 1, season):
        raise ValueError("Unexpected calendar revision")
    rows, skipped = [], []
    previous = None
    for block in blocks[2:]:
        title, *lines = re.split(r"<br\s*/?>", block)
        title = clean(title)
        heading = re.fullmatch(r"([A-Za-z]+)(?: (\d{4}))?", title)
        if not heading or heading[1] not in MONTHS:
            raise ValueError("Missing or unexpected monthly heading")
        year, month = int(heading[2] or season), MONTHS[heading[1]]
        if year not in (season - 1, season) or (previous and previous >= (year, month)):
            raise ValueError("Calendar months out of order")
        previous = year, month
        for number, raw in enumerate(lines, 1):
            line = clean(raw)
            try:
                row = listing(line, year, month)
            except ValueError:
                skipped.append(f"{title} entry {number}: {line[:120]}")
                continue
            link = EventLink()
            link.feed(raw)
            if link.url:
                row["event_url"] = link.url
            rows.append(row)
    if not rows:
        raise ValueError("No verifiable calendar entries")
    if len({(r["start_date"], r["end_date"], r["listing"]) for r in rows}) != len(rows):
        raise ValueError("Duplicate calendar entry")
    return rows, season, updated.isoformat(), skipped


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=["surfingnz.co.nz"], timeout=14, max_bytes=700000)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the source page")
    return body.decode("utf-8")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Part of the listing, e.g. a beach or series")
    parser.add_argument("--on", help="Date as published, YYYY-MM-DD")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not plain(args.search):
            raise Invalid("Enter nonblank search text")
        if args.on is not None:
            try:
                if date.fromisoformat(args.on).isoformat() != args.on:
                    raise ValueError
            except ValueError:
                raise Invalid("Use YYYY-MM-DD") from None
        page = fetch_text(url)
        today = datetime.now(NZ).date()
        listed, season, updated, skipped = parse(page, today)
        rows = [r for r in listed if (not args.search or plain(args.search) in plain(r["listing"]))
                and (not args.on or r["start_date"] <= args.on <= r["end_date"])]
        if skipped:
            warning = f"Skipped {len(skipped)} calendar entries: " + " | ".join(skipped)
            if not rows:
                raise ValueError("Cannot verify a match. " + warning)
        if not rows:
            raise Invalid("No matching listing in the main season calendar")
        meta = provenance(url, OWNER, latest_data=updated)
        meta.update(season=season, listed=len(listed), returned=len(rows), paging_complete=True,
                    partial=True, warning=NOTE, time_zone="Dates as published. No time zone stated.")
        if skipped:
            meta.update(skipped_count=len(skipped), skipped_records=skipped)
            meta["warning"] += " " + warning
        if max(row["end_date"] for row in listed) < today.isoformat():
            meta["warning"] += " All listed dates have passed. Upcoming events unknown."
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify surfing calendar: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']} | {len(rows)}/{len(listed)} | season {season} | updated {updated}")
        print(meta["warning"])
        print(meta["time_zone"])
        for row in rows:
            print(row["start_date"], row["end_date"], row["listing"], sep=" | ")
            if "event_url" in row:
                print(row["event_url"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
