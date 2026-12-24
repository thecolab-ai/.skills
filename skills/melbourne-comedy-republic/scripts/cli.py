#!/usr/bin/env python3
"""Read the dated What's On calendar at Comedy Republic in Melbourne."""
import argparse
import html
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Comedy Republic"
HOST = "www.comedyrepublic.com.au"
BASE = f"https://{HOST}"
URL = BASE + "/whats-on/"
NOTICE = ("Calendar only. Update time, ticket availability and final prices unknown. "
          "Sessions may have passed or changed. Citizens offers have conditions and limited availability. "
          "Free member tickets excluded during Melbourne International Comedy Festival.")


class Invalid(ValueError):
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


def today():
    try:
        return datetime.now(ZoneInfo("Australia/Melbourne")).date()
    except ZoneInfoNotFoundError:
        # Without tzdata, verify the local calendar day only when both offsets agree.
        now = datetime.now(timezone.utc)
        standard, summer = [(now + timedelta(hours=h)).date() for h in (10, 11)]
        if standard != summer:
            raise ValueError("Cannot verify Melbourne date near midnight without time zone data")
        return standard


def one(pattern, text):
    item, = re.findall(pattern, text, re.S)
    return item


def visible_text(markup):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def withdrawn(markup):
    return re.search(r"""<(?:strike|s|del|script|style)\b|line-through|\shidden\b|aria-hidden\s*=\s*["']?true"""
                     r"|display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)|\ufffd", markup, re.I)


def performance(card, day):
    # The thumbnail alone is decorative and marked aria-hidden.
    card = re.sub(r'<div class="cr-art[^"]*"[^>]*>\s*<img[^>]*>\s*</div>', '', card)
    if withdrawn(card):
        raise ValueError
    title = visible_text(one(r'<h3\b[^>]*wo-row__title[^>]*>(.*?)</h3>', card))
    price = visible_text(one(r'<p\b[^>]*wo-row__price[^>]*>(.*?)</p>', card))
    info = visible_text(one(r'<p\b[^>]*wo-row__meta[^>]*>(.*?)</p>', card))
    time = visible_text(one(r'<span class="cr-tix__body">(.*?)</span>', card))
    slot = datetime.strptime(time, "%I:%M%p").strftime("%H%M")
    links = [unescape(h) for h in re.findall(r'<a\b[^>]*\bhref="([^"]+)"', card)]
    if not title or len(links) != 2 or links[0] != links[1]:
        raise ValueError
    if not re.fullmatch(re.escape(BASE) + r"/shows/[a-z0-9-]+/\?date=" + day + "&slot=" + slot, links[0]):
        raise ValueError
    if price and not re.fullmatch(r"(?:\$\d+(?:\.\d\d)?(?: / (?:Citizens \$\d+(?:\.\d\d)?|Free for Citizens))?|Free)", price):
        raise ValueError
    if visible_text(card) != " ".join(filter(None, (title, info, price, time))):
        raise ValueError
    return dict(date=day, time=time, show=title, details=info or None, price=price or None, url=links[0])


def parse(page, current):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    page = re.sub(r"<(script|style|svg)\b.*?</\1>", "", page, flags=re.I | re.S)
    if "</html>" not in page or re.search(r"pagination|load more", page, re.I):
        raise ValueError("Truncated or paginated calendar")
    empty_page.no_next_page(page)
    stamp = one(r'aria-current="date"[^>]*data-wo-date="([^"]+)"', page)
    if date.fromisoformat(stamp) > current:
        raise ValueError(f"Future calendar day {stamp}")
    body = one(r'<section class="wo-main"[^>]*>(.*?)<template data-wo-stash>', page)
    days = re.split(r'(?=<div class="wo-day(?: |"))', body)
    if days[0].strip() or len(days) == 1:
        raise ValueError("Missing or changed calendar days")
    rows, skipped = [], []
    total = 0
    for block in days[1:]:
        head, *cards = re.split(r'(?=<article\b)', block)
        if not cards and not re.fullmatch(
                r'<div class="wo-day"[^>]*>\s*<div class="wo-day__head">\s*'
                r'<h2\b[^>]*>[^<]+</h2>\s*</div>\s*<div class="wo-rows">\s*</div>\s*</div>\s*',
                block):
            raise ValueError("Changed empty calendar day")
        try:
            day = one(r'data-wo-date="([^"]+)"', head)
            when = date.fromisoformat(day)
            label = visible_text(one(r'<h2\b[^>]*>(.*?)</h2>', head))
            if (when < current or when.isoformat() != day or withdrawn(head)
                    or label != when.strftime(f"%A {when.day} %B")):
                raise ValueError
        except ValueError:
            if not cards:
                raise ValueError("Unrecognised empty calendar date") from None
            day = None
        for card in cards:
            total += 1
            name = f"row {total} ({day or 'unverified date'})"
            try:
                if day is None or card.count("</article>") != 1:
                    raise ValueError
                rows.append(performance(card.partition("</article>")[0], day))
            except ValueError:
                skipped.append(name)
    if total != body.count("<article") or total < page.count("wo-row__title") or (total and not rows):
        raise ValueError("Incomplete or unrecognised show listing")
    if not total:
        empty_page.check(page)
    counts = Counter(row["url"] for row in rows)
    skipped.extend("Duplicate " + r["url"] for r in rows if counts[r["url"]] > 1)
    rows = [r for r in rows if counts[r["url"]] == 1]
    if total and not rows:
        raise ValueError("No verifiable sessions")
    return rows, skipped, stamp


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--date", help="Melbourne calendar date YYYY-MM-DD")
    parser.add_argument("--search", help="part of show title")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER)
    try:
        args = parser.parse_args(argv)
        if args.date is not None and date.fromisoformat(args.date).isoformat() != args.date:
            raise Invalid("Use YYYY-MM-DD")
        query = plain(args.search) if args.search is not None else ""
        if args.search is not None and not query:
            raise Invalid("Supply a show name")
    except ValueError as exc:
        return error_envelope(2, str(exc), meta)
    try:
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=16, max_bytes=2000000, same_page=True)
        current = today()
        rows, skipped, stamp = parse(page, current)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Comedy Republic calendar: {exc}", meta)
    notice = NOTICE
    if stamp < current.isoformat():
        notice += " Calendar marker is old. New sessions may be missing."
    matches = [r for r in rows if (not args.date or args.date == r["date"]) and query in plain(r["show"])]
    meta.update(latest_data=stamp, timezone="Australia/Melbourne", currency="AUD", notice=notice,
                total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                skipped=skipped, skipped_count=len(skipped), partial=bool(skipped))
    if not rows:
        meta["notice"] += " No sessions listed in the calendar. Show availability unknown."
    elif not matches and skipped:
        return error_envelope(6, "No verified match. Unreadable sessions could match.", meta)
    elif not matches:
        return error_envelope(2, "No matching verified session. Other shows or dates may exist.", meta)
    return result_envelope(matches, meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *m.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print("Calendar", m["latest_data"], m["timezone"], "AUD", m["returned"], "of", m["total"], "sessions")
        print(data["meta"]["notice"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["date"], row["time"], row["show"], row["details"] or "", row["price"] or "price unknown", row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
