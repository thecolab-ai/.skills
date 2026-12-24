#!/usr/bin/env python3
"""Read Alice Cinemas' dated Today or Tomorrow programme in Christchurch."""
import unicodedata
import argparse
from datetime import datetime, timedelta
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import empty_page
import nzfetch

URL = "https://alice.co.nz/"
OWNER = "Alice Cinemas (Curiouser and Curiouser Ltd)"
ZONE = "Pacific/Auckland"
UNLISTED = "Sorry! Session times for this date are not available yet."
NOTICE = ("Listed start times only, including earlier sessions. Seat availability unknown. "
          "Check the film page for classification details and programme changes.")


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


def clean(raw):
    value = " ".join(html.unescape(raw).split())
    if not value.isprintable() or "\ufffd" in value:
        raise ValueError("Unreadable film label")
    return value


def heading(day):
    weekday = "Mon Tue Wed Thu Fri Sat Sun".split()[day.weekday()]
    month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[day.month - 1]
    suffix = "th" if 11 <= day.day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day.day % 10, "th")
    return f"{weekday} {day.day}{suffix} {month} {day.year}"


def sessions(card, date):
    (slug, title), = re.findall(
        r'<h3 class="movie-title"><a target="_self" href="https://alice\.co\.nz/movies/([a-z0-9-]+)/">([^<]+)</a></h3>',
        card)
    rating, = re.findall(r'src="https://alice\.co\.nz/wp-content/uploads/ratings/([a-z0-9]+)-nz\.svg"', card)
    note, = re.findall(r'<div class="rating-text"><span>([^<]*)</span></div>', card)
    title = clean(title)
    parts = card.split('<div class="session-container">')[1:]
    if not title or not parts or len(parts) != card.count('class="time"'):
        raise ValueError("Incomplete film or session")
    rows = []
    for part in parts:
        clock, = re.findall(r'<span class="time">([^<]+)</span>', part)
        if not re.fullmatch(r"(?:0?[1-9]|1[0-2]):[0-5]\d [AP]M", clock) or part.count("Book Seats") != 1:
            raise ValueError("Changed session time or label")
        hour, minute = map(int, clock[:-3].split(":"))
        hour = hour % 12 + (12 if clock.endswith("PM") else 0)
        rows.append(dict(title=title, film_url=URL + "movies/" + slug + "/", date=date.isoformat(),
                         start=f"{hour:02}:{minute:02}", classification=rating.upper(), rating_note=clean(note) or None))
    return rows


def parse(page, day, date):
    if "</html>" not in page:
        raise ValueError("Incomplete listing")
    empty_page.no_next_page(page)
    start = f'<div id="{day}" class="whatson">'
    end = '<div id="tomorrow-tab"' if day == "today" else '<div id="choose-a-day-tab"'
    if page.count(start) != 1 or page.count(end) != 1:
        raise ValueError("Missing daily programme")
    panel, _ = page.split(start)[1].split(end)
    labels = re.findall(r'<h3 class="whatson-title">([^<]+)</h3>', panel)
    if not labels:
        # Seen late in the evening, when a picture replaces today's programme. It says nothing in words.
        raise ValueError("The page shows no dated programme for this day")
    label, = labels
    if re.sub(r"^([A-Za-z]{3} )0", r"\1", label) != heading(date):
        if day == "today" and re.sub(r"^([A-Za-z]{3} )0", r"\1", label) == heading(date - timedelta(days=1)):
            return parse(page, "tomorrow", date)
        raise ValueError(f"Stale or changed listing. Expected {heading(date)}")
    if not any(marker in panel for marker in ("movie-wrapper", "movie-title", "session-container", "Book Seats")):
        tab = re.search(rf'<div id="{day}-tab"(?:(?!<div id=).)*$', page.split(start)[0], re.S)
        if not tab:
            raise ValueError("Missing daily programme")
        # The date heading above is the query. The notice must be readable inside the same tab.
        empty_page.whole(page)
        empty_page.check(page, region=tab[0] + start + panel, notice=UNLISTED)
        return []
    rows = []
    for card in panel.split('<div class="movie-wrapper">')[1:]:
        rows.extend(sessions(card, date))
    if (not rows or len(rows) != panel.count("session-container") or len(rows) != panel.count("Book Seats")
            or len({(r["film_url"], r["start"]) for r in rows}) != len(rows)
            or len({r["film_url"] for r in rows}) != panel.count('class="movie-title"')):
        raise ValueError("Incomplete or duplicate cinema sessions")
    return sorted(rows, key=lambda row: row["start"])


def lookup(day, title=None):
    if title is not None and not plain(title):
        raise Invalid("Provide a film title")
    page = nzfetch.fetch_text(URL, allowed_hosts={"alice.co.nz"}, timeout=15, max_bytes=1_500_000, same_page=True)
    date = datetime.now(NZ).date() + timedelta(days=int(day == "tomorrow"))
    rows = parse(page, day, date)
    matches = [r for r in rows if title is None or plain(title) in plain(r["title"])]
    if rows and not matches:
        raise Invalid(f"No title matching this text in the {date} listings")
    meta = provenance(URL, OWNER, latest_data=date.isoformat(), licence="All rights reserved")
    meta.update(total=len(rows), returned=len(matches), paging_complete=True, timezone=ZONE, warning=NOTICE)
    if not rows:
        meta["warning"] += " No session times listed. Screenings are unknown."
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("day", choices=["today", "tomorrow"])
    parser.add_argument("--title", help="film title substring ignoring case")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.day, args.title)
    except (ValueError, KeyError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        message = f"Session times unknown. {exc}"
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}. Session times unknown."
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['latest_data']} {ZONE} | {meta['returned']}/{meta['total']} sessions | {meta['warning']}")
        for row in data["results"]:
            print(row["start"], row["title"], row["classification"], row["rating_note"] or "–",
                  row["film_url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
