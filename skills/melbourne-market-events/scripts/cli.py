#!/usr/bin/env python3
"""Read Queen Victoria Market's dated Upcoming Events listing."""
import argparse
from collections import Counter
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

# A link can have several space-separated rel tokens.
PAGING = re.compile(r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)next(?=[\s"'/>])|load more|pagination""", re.I)

URL = "https://qvm.com.au/whats-on/"
OWNER = "Queen Victoria Market"
ZONE = "Australia/Melbourne"
NOTE = ("Upcoming Events only. Dates are listing ranges, not daily sessions. Times as printed. "
        "Check the event link for exceptions, exact location and availability. "
        "Dollar prices assumed AUD. Page revision unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def one(pattern, source):
    match, = re.findall(pattern, source, re.S)
    return match


def label(value):
    value = " ".join(unescape(value).replace("\u2060", "").split())
    if not value or "\ufffd" in value:
        raise ValueError("Unreadable label")
    return value


def check_date_label(printed, start, end, today):
    if " to " in printed:
        first, last = printed.split(" to ", 1)
        if first.isdigit() and start.month == end.month and start.year == end.year:
            first += end.strftime(" %B")
        for value, expected in ((first, start), (last, end)):
            if value not in (f"{expected.day} {expected:%B}", f"{expected.day} {expected:%B %Y}"):
                raise ValueError("Printed dates disagree with listing range")
        return
    # Recurring cards print just one date, sometimes across the year boundary.
    for year in range(max(start, today).year, end.year + 1):
        try:
            candidate = datetime.strptime(f"{printed} {year}", "%d %B %Y").date()
        except ValueError:
            continue
        if max(start, today) <= candidate <= end:
            return
    raise ValueError("Printed date is past or outside listing range")


def categories(card):
    """Read the visible category links and check them against the card filters."""
    groups = re.findall(r'<ul class="whats-on-card__tags">(.*?)</ul>', card, re.S)
    types = re.findall(r'\bdata-types="([^"]*)"', card)
    if len(groups) != 1 or len(types) != 1:
        return None
    item = re.compile(r'<li>\s*<a class="whats-on-tag" href="https://qvm\.com\.au/whats-on-category/'
                      r'([a-z0-9-]+)/">([^<]+)</a>\s*</li>')
    if item.sub("", groups[0]).strip():
        return None  # An unrecognised visible tag would make the list incomplete.
    tags = item.findall(groups[0])
    if not tags or sorted(key for key, _ in tags) != sorted(types[0].split()):
        return None
    try:
        return [label(text) for _, text in tags]
    except ValueError:
        return None


def event(card, today):
    # The dynamic "On now" badge is normally hidden and never used for status.
    card = card.replace("data-on-now hidden>", "data-on-now>")
    if re.search(r'<(?:s|strike|del)\b|\shidden\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden',
                 card, re.I):
        raise ValueError("Withdrawn content")
    url, title = one(r'<h3 class="whats-on-card__title"><a href="([^"]+)">([^<]+)</a></h3>', card)
    if (not re.fullmatch(re.escape(URL) + r"[a-z0-9-]+/", url)
            or one(r'<a class="whats-on-card__more" href="([^"]+)"', card) != url):
        raise ValueError("Ambiguous event link")
    start, end = one(r'data-dates="([0-9]{8})-([0-9]{8})(?::[1-7]+)?"', card)
    start, end = [datetime.strptime(s, "%Y%m%d").date() for s in (start, end)]
    if end < start or end < today:
        raise ValueError("Expired or reversed date range")
    date_label = label(one(r'<span class="sr-only">([^<]+)</span>', card.split("<h3", 1)[0]))
    check_date_label(date_label, start, end, today)
    meta = one(r'<ul class="whats-on-card__meta">(.*?)</ul>', card)
    schedule, price = one(
        r'^\s*<li class="whats-on-card__meta-row"><span>([^<]+)</span></li>\s*'
        r'<li class="whats-on-card__meta-row whats-on-card__meta-row--cost">'
        r'<span class="whats-on-card__cost-label">Price</span><span>([^<]+)</span></li>\s*$', meta)
    schedule, price = label(schedule), label(price)
    if price == "$":
        raise ValueError("Missing amount")
    warning = None
    clock = r"(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*([ap]m)"
    times = re.findall(clock, schedule.lower())
    if len(times) == 2:
        start_time, finish_time = [(int(h) % 12 + 12 * (period == "pm"), int(m or 0))
                                   for h, m, period in times]
        if finish_time <= start_time:
            warning = "End time is no later on the clock than start. Check the event page."
    return dict(title=label(title), url=url, date_label=date_label, range_start=start.isoformat(),
                range_end=end.isoformat(), schedule=schedule, price_label=price, time_warning=warning,
                categories=categories(card))


def parse(page, today):
    page = re.sub(r"<(script|style|svg)\b.*?</\1>|<!--.*?-->", "", page, flags=re.I | re.S)
    if "</html>" not in page or PAGING.search(page):
        raise ValueError("Incomplete or paginated listing")
    section = one(r'<section id="upcoming-events"[^>]*data-timezone="Australia/Melbourne"[^>]*>'
                  r'(.*?)<div class="whats-on-empty"', page)
    total = int(one(r'<strong data-whats-on-count>([0-9]+) events?</strong>', section))
    counts = re.findall(r'data-whats-on-month-count>([0-9]+) events?</span>', section)
    cards = re.findall(r'<article\b.*?</article>', section, re.S)
    if not total and (not counts or re.search(r"whats-on-card|data-dates|unable to load|unavailable|failed to load", section, re.I)):
        raise ValueError("Cannot verify an empty event listing")
    if (total != sum(map(int, counts)) or total != len(cards)
            or total != section.count("<article") or total != section.count("</article>")):
        raise ValueError("Missing or inconsistent event counts")
    rows, skipped, skipped_titles = [], [], []
    links = Counter(re.findall(r'<h3 class="whats-on-card__title"><a href="([^"]+)"', section))
    for pos, card in enumerate(cards, 1):
        try:
            row = event(card, today)
            if links[row["url"]] != 1:
                raise ValueError("Duplicate event")
            rows.append(row)
        except ValueError:
            skipped.append(f"Upcoming event {pos}")
            titles = re.findall(r'<h3 class="whats-on-card__title"><a [^>]+>([^<]+)</a></h3>', card)
            skipped_titles.append(unescape(titles[0]).strip() if len(titles) == 1 else None)
    if total and not rows:
        raise ValueError("No verifiable unexpired events")
    meta = source()
    warning = NOTE if total else "No events listed. Future dates unknown."
    if any(row["categories"] is None for row in rows):
        warning += " Some event categories could not be verified."
    meta.update(total=total, returned=len(rows), partial=bool(skipped), skipped=skipped,
                skipped_count=len(skipped), skipped_titles=skipped_titles, paging_complete=True,
                timezone=ZONE, warning=warning)
    return result_envelope(rows, meta)


def source():
    return provenance(URL, OWNER, licence="© Queen Victoria Market. All rights reserved.")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    try:
        parser.parse_args(argv)
        zone = ZoneInfo(ZONE)
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"qvm.com.au"}, timeout=15, max_bytes=1500000)
        if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Redirect changed the requested page")
        page = raw.decode("utf-8", "replace")
        return parse(page, datetime.now(zone).date())
    except Invalid as exc:
        return error_envelope(2, str(exc), source())
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Melbourne time zone data", source())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              source(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify upcoming events: {exc}", source())


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "events.", ZONE, m["warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"])
            for position, title in zip(m["skipped"], m["skipped_titles"]):
                print(position, title or "unknown title")
        for row in data["results"]:
            print("{title} | {date_label} | {schedule} | {price_label}".format(**row))
            if row["categories"]:
                print("Categories", ", ".join(row["categories"]))
            if row["time_warning"]:
                print(row["time_warning"])
            print("Listing range", row["range_start"], "to", row["range_end"], row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
