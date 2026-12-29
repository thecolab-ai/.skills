#!/usr/bin/env python3
"""Read Adelaide Oval's event calendar by date or event title."""
import html, re, unicodedata
import argparse
from datetime import date, datetime
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html

URL = "https://www.adelaideoval.com.au/whats-on/"
OWNER = "Adelaide Oval SMA Ltd"
ZONE = "Australia/Adelaide"
NOTICE = ("Venue listings may change or include events already under way or finished. "
          "The start time applies only to the first day. Daily sessions and finish times unknown.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or repeated event field")
    return matches[0]


def event(card, zone):
    if ("\ufffd" in html.unescape(card) or "</a>" not in card or card.count('itemprop="event"') != 1
            or card.count("archive-filter-item") != 1 or card.count('itemprop="startDate"') != 1):
        raise ValueError("Unreadable event card")
    _, encoded = one(r"""data-event-types=(["'])(.*?)\1""", card)
    kinds = json.loads(html.unescape(encoded))
    if not isinstance(kinds, list) or not all(isinstance(k, str) and plain(k) for k in kinds):
        raise ValueError("Invalid event categories")
    url = one(r'<a href="(https://www\.adelaideoval\.com\.au/events/[a-zA-Z0-9_-]+/)"', card)
    title = html.unescape(one(r'<h5 class="card-title" itemprop="name">([^<]+)</h5>', card)).strip()
    month = one(r'data-event-date="([0-9]{4}-[0-9]{2})"', card)
    stamp, label = one(r'<strong class="card-meta" itemprop="startDate" content="([^"]+)">([^<]+)</strong>', card)
    if not title or stamp != label:
        raise ValueError("Blank title or conflicting times")
    local = datetime.strptime(month[:4] + " " + label, "%Y %A %d %B, %I:%M %p")
    first = local.replace(tzinfo=zone)
    if (first.strftime("%Y-%m") != month or first.strftime("%A") != label.split()[0]
            or first.utcoffset() != first.replace(fold=1).utcoffset()):
        raise ValueError("Inconsistent or ambiguous event date")
    short = one(r'<div class="card-short-date">(.*?)</div>', card)
    day = first.date()
    finish = day
    if "multiday" in short:
        start_label = one(r'<span class="multiday-start-date-card">(\d+)<strong>(\w+)</strong></span>', short)
        last_day, last_month = one(r'<span class="multiday-end-date-card">(\d+)<strong>(\w+)</strong></span>', short)
        end_month = datetime.strptime(last_month, "%b").month
        finish = date(day.year + (end_month < day.month), end_month, int(last_day))
        if not 1 <= (finish - day).days <= 31:
            raise ValueError("Unverified multi-day date span")
    else:
        start_label = one(r"<span>(\d+)<strong>(\w+)</strong></span>", short)
    if int(start_label[0]) != day.day or start_label[1] != day.strftime("%b"):
        raise ValueError("Date badge disagrees with start")
    return dict(title=title, first_start=first.isoformat(timespec="minutes"),
                last_date=finish.isoformat(), published_start=label, url=url, event_types=kinds)


def matches(row, term):
    # The calendar uses "v" between opponents and hyphenated filter labels.
    return (term in plain(row["title"])
            or re.sub(r"\b(?:vs\.?|versus)(?=\s)", "v", term) in plain(row["title"])
            or any(term == plain(kind) for kind in row["event_types"]))


def parse(page, zone, today):
    page = visible_html(page)
    if "</html>" not in page or re.search(
            r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next\b|class=['"][^'"]*(?:pagination|page-numbers)""", page, re.I):
        raise ValueError("Incomplete or paged venue calendar")
    count = int(one(r'<strong id="event-count">(\d+)</strong>', page))
    listing = one(r'<section class="events--list"[^>]*>(.*?)</section>', page)
    if not count:
        if (listing.strip() or 'itemprop="event"' in page or "archive-filter-item" in page
                or re.search(r"\ufffd|temporarily unavailable|maintenance|service unavailable", page, re.I)):
            raise ValueError("Unexpected content on empty calendar")
        return [], []
    prefix, *cards = re.split(r'(?=<div (?:data-event-types=|[^>]*class="archive-filter-item\b))', listing)
    if len(cards) != count or re.search(r'itemprop="(?:event|startDate)"|archive-filter-item', prefix):
        raise ValueError("Event cards disagree with venue count")
    rows, skipped, seen = [], [], set()
    for pos, card in enumerate(cards, 1):
        try:
            row = event(card, zone)
            key = row["first_start"], row["url"]
            if key in seen:
                raise ValueError("Repeated event")
            seen.add(key)
            rows.append(row)
        except (ValueError, OverflowError) as exc:
            title = re.search(r'<h5\b[^>]*>(.*?)</h5>', card, re.S)
            name = html.unescape(re.sub("<[^>]+>", "", title[1])).strip() if title else None
            skipped.append(dict(position=pos, title=name, reason=str(exc)))
    if not rows or all(r["last_date"] < today.isoformat() for r in rows):
        raise ValueError("Stale calendar with no remaining dates")
    return rows, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--date", help="Adelaide calendar date YYYY-MM-DD, including multi-day spans")
    parser.add_argument("--find", help="title substring or exact venue category (e.g. cricket)")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.date is not None:
            try:
                if date.fromisoformat(args.date).isoformat() != args.date:
                    raise ValueError
            except ValueError:
                raise Invalid("Choose a calendar date YYYY-MM-DD")
        if args.find is not None and not plain(args.find):
            raise Invalid("Enter a nonblank search term")
        zone = ZoneInfo(ZONE)
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=["www.adelaideoval.com.au"], timeout=12,
                                            max_bytes=1500000, expect_json=False)
        if final != URL:
            raise ValueError("Unexpected calendar redirect")
        page = raw.decode("utf-8", "replace")
        today = datetime.now(zone).date()
        rows, skipped = parse(page, zone, today)
        results = [r for r in rows if (not args.date or r["first_start"][:10] <= args.date <= r["last_date"])
                   and (not args.find or matches(r, plain(args.find)))]
        meta = provenance(URL, OWNER)
        meta.update(timezone=ZONE, listed=len(rows) + len(skipped), returned=len(results), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    first_date=min((r["first_start"][:10] for r in rows), default=None),
                    last_date=max((r["last_date"] for r in rows), default=None),
                    notice=NOTICE, update_date=None)
        if skipped and not results:
            return error_envelope(6, "Unreadable events may affect this search", meta)
        if rows and not results:
            raise Invalid("No matching events listed. Dates outside this calendar are unknown.")
        if not rows:
            meta["notice"] += " No events listed. Check with the venue for changes."
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Australia/Adelaide time zone data required", provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify Adelaide Oval listings: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" not in argv and m.get("skipped"):
        print("Partial, skipped", m["skipped_count"], *m["skipped"], file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"], "| update date unknown")
        print(m["returned"], "of", m["listed"], "events | full page read |", ZONE)
        print(m["notice"])
        for row in data["results"]:
            print(row["title"], row["first_start"], "through", row["last_date"],
                  ", ".join(row["event_types"]) or "No category listed", row["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
