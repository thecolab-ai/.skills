#!/usr/bin/env python3
"""Read the Civic Theatre Newcastle What's On calendar."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "civictheatrenewcastle.com.au"
ROOT = "https://" + HOST
# The server renders cumulative pages of 12 shows. Request up to ten in a single GET.
URL = ROOT + "/whats-on?page=9"
NOTICE = ("Civic Theatre listings only. Dates are Newcastle calendar dates. A range may have gaps. "
          "Flags are as displayed. Session times, current availability and listing update time unknown.")
LICENCE = "© City of Newcastle. No open licence stated."
ZONE = "Australia/Sydney"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def markup_text(value):
    out = " ".join(html.unescape(value).split())
    if not out:
        raise ValueError("Empty show field")
    return out


def dates(value):
    match = re.fullmatch(r"(\d{1,2})(?: ([A-Za-z]+)(?: (\d{4}))?)?\s*[–-]\s*"
                         r"(\d{1,2}) ([A-Za-z]+) (\d{4})", value)
    if match:
        first, month, year, last, end_month, end_year = match.groups()
        start = f"{first} {month or end_month} {year or end_year}"
        end = f"{last} {end_month} {end_year}"
    else:
        start = end = value
    start, end = [datetime.strptime(s, "%d %B %Y").date() for s in (start, end)]
    if end < start:
        raise ValueError("Reversed dates")
    return start.isoformat(), end.isoformat()


def parse(page, today):
    if (page.count("</html>") != 1 or "\ufffd" in page or "Civic Theatre Newcastle" not in page
            or re.search(r"""infinite-scroll-pager|event-listing__more|href=['"]\?page=""", page)):
        raise ValueError("Missing or incomplete calendar, or more pages available")
    empty_page.no_next_page(page)
    if "event-listing__grid" not in page and "show-card" not in page:
        # An empty calendar replaces the grid with this notice.
        notice, = re.findall(r'<div class="event-listing__empty[^"]*">([^<]*)</div>', page)
        if not re.match(r"No shows\b", notice.strip()):
            raise ValueError("Unrecognised empty calendar")
        empty_page.check(page, notice=notice)
        return []
    if ">All shows</h2>" not in page or page.count("event-listing__grid") != 1:
        raise ValueError("Missing or changed calendar")
    cards = re.findall(r'<article class="show-card .*?</article>', page, re.S)
    if (not 12 < len(cards) < 120 or len(cards) != page.count('class="show-card ')
            or len(cards) != page.count('href="/whats-on/')):
        raise ValueError("Unexpected cumulative calendar size")
    rows = []
    for card in cards:
        path, = re.findall(r'href="(/whats-on/[a-z0-9-]+)"', card)
        title, = re.findall(r'<h3>([^<>]+)</h3>', card)
        category, = re.findall(r'<span class="show-card__category [^"]*">([^<>]+)</span>', card)
        details, = re.findall(r'<div class="show-card__metadata [^"]*">(.*?)</div>', card, re.S)
        when, venue = re.findall(r'<span>\s*<img[^>]*>\s*([^<>]+?)\s*</span>', details)
        flags = re.findall(r'<span class="show-card__flag [^"]*">([^<>]+)</span>', card)
        if len(flags) > 1 or len(flags) != card.count("show-card__flag") or details.count("<span") != 2:
            raise ValueError("Changed show fields")
        start, end = dates(markup_text(when))
        rows.append(dict(title=markup_text(title), dates=markup_text(when), start_date=start, end_date=end,
                         venue=markup_text(venue), category=markup_text(category), flag=markup_text(flags[0]) if flags else None,
                         url=ROOT + path))
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Duplicate show links")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM intersecting a listed date or range")
    parser.add_argument("--title", help="part of a show title")
    parser.add_argument("--venue", help="part of the venue label")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "City of Newcastle", licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.month is not None and not re.fullmatch(r"[1-9][0-9]{3}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use YYYY-MM for --month")
        if any(v is not None and not plain(v) for v in (args.venue, args.title)):
            raise InputError("Supply a non-blank venue or title")
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000, same_page=True)
        meta = provenance(URL, "City of Newcastle", licence=LICENCE)
        today = datetime.now(ZoneInfo(ZONE)).date()
        rows = parse(page, today)
        selected = [r for r in rows if (not args.month or r["start_date"][:7] <= args.month <= r["end_date"][:7])
                    and (not args.title or plain(args.title) in plain(r["title"]))
                    and (not args.venue or plain(args.venue) in plain(r["venue"]))]
        meta.update(listed=len(rows), matched=len(selected), paging_complete=True, publisher_total=None,
                    latest_data=None, timezone=ZONE, notice=NOTICE)
        if any(r["end_date"] < today.isoformat() for r in rows):
            meta["notice"] += " Calendar includes past shows. Check the listed dates."
        if not rows:
            meta["notice"] += " No shows listed in this calendar. Future schedule unknown."
        elif not selected:
            raise InputError("No matching shows in the published calendar. Check filters or omit them.")
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify calendar: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{LICENCE}\n{URL} · retrieved {meta['retrieved_at']}\n{meta['notice']}")
        print(f"{meta['matched']} of {meta['listed']} shows · {ZONE}")
        for row in data["results"]:
            print(f"{row['dates']} · {row['title']} · {row['venue']} · {row['category']}"
                  + (f" · {row['flag']}" if row["flag"] else ""))
            print(row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
