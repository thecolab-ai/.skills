#!/usr/bin/env python3
"""Read one Light House Cinema venue schedule in Wellington, NZ."""
import argparse
from datetime import date, datetime, timedelta
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Light House Cinema"
BASE = "https://www.lighthousecinema.co.nz/schedule"
VENUES = {"petone": "1", "cuba": "2", "pauatahanui": "3"}
NOTICE = "Published sessions only, including earlier starts. Programme may change or be incomplete. Availability unknown."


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


def local(ts):
    return datetime.fromtimestamp(int(ts), nztime.NZ)


def headings(page, today):
    labels = re.findall(
        r'<div class="schedule-date-heading [^"]*" data-ts="(\d+)" data-index="(-?\d+)" *> '
        r'<div class="schedule-weekday-label"> (\w+) </div> '
        r'<div class="schedule-daydate-label"> (\d+) </div> '
        r'<div class="schedule-monthdate-label"> (\w+) </div>', page)
    if not labels or len(labels) != page.count('<div class="schedule-date-heading '):
        raise ValueError("Missing or incomplete calendar")
    dates = []
    anchor = local(labels[0][0]).date() - timedelta(days=int(labels[0][1]))
    if anchor > today:
        raise ValueError("Future schedule date")
    for stamp, index, weekday, number, month in labels:
        dt = local(stamp)
        if (dt.strftime("%a %d %b %H:%M:%S") != f"{weekday} {number} {month} 00:00:00"
                or dt.date() != anchor + timedelta(days=int(index))
                or (dates and int(index) != int(dates[-1][1]) + 1)):
            raise ValueError("Stale schedule or inconsistent date labels")
        dates.append((stamp, index))
    if "0" not in dict(dates).values() or not any(local(ts).date() == today for ts, _ in dates):
        raise ValueError("Today's heading missing")
    return dates


def sessions(block, venue, dates):
    venue_id = VENUES[venue]
    (name, title, film, vid), = re.findall(
        r'<span class="venue-name"> <a [^>]+>([^<]+)</a> </span> '
        r'<span class="movie-name [^"]+"> <a [^>]+> - ([^<]+)</a> </span> </div> '
        r'<div class="film-venue-schedule" id="f(\d+)v\d+-schedule" data-venue="(\d+)">', block)
    if name.lower() != venue or vid != venue_id or not title.strip():
        raise ValueError("Wrong venue or missing title")
    days = re.split(r'<div class="schedule-day [^"]+" [^>]+data-ts="(\d+)" data-index="(-?\d+)">', block)
    if list(zip(days[1::3], days[2::3])) != dates:
        raise ValueError("Film calendar columns changed")
    for stamp, body in zip(days[1::3], days[3::3]):
        for session in body.split('id="session-')[1:]:
            match = re.match(
                r'\d+" class="session" data-time="(\d+)" data-film="(\d+)" '
                r'data-venue="(\d+)" data-cinema="([^"]+)"> <div class="session-time [^"]+"> '
                r'(?:<a [^>]*time-book-link"[^>]*> ([^<]+) </a>|([^<]+)) </div>', session)
            if not match:
                continue
            ts, fid, site, screen, linked, plain = match.groups()
            try:
                start = local(ts)
            except (ValueError, OverflowError, OSError):
                continue
            if (fid != film or site != venue_id or start.date() != local(stamp).date()
                    or start.strftime("%I:%M%p").lower().lstrip("0") != (linked or plain) or start.second
                    or not re.fullmatch(r"Cinema \d+", screen)):
                continue
            yield dict(film=html.unescape(title).strip(), screen=screen, start=start.isoformat())


def parse(page, url, venue, day, query, today):
    page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.S)
    page = " ".join(page.split())
    if page.count("</html>") != 1 or re.search(r"""rel=['"]next['"]|[?&]page=\d""", page, re.I):
        raise ValueError("Incomplete or paged schedule")
    dates = headings(page, today)
    last = local(dates[-1][0]).date()
    if not today <= day <= last:
        raise InputError(f"Choose a date between {today} and {last}")
    blocks = page.split('class="venue-schedule-heading"> ')[1:]
    if (not blocks or len(blocks) != page.count('class="schedule-film-container ')
            or len(blocks) * len(dates) != page.count('class="schedule-day ')):
        raise ValueError("Incomplete film grid")
    rows = [row for block in blocks for row in sessions(block, venue, dates)]
    counts = {page.count(marker) for marker in ('id="session-', 'data-time=', 'class="session-time ')}
    if not rows or len(counts) != 1 or len({(r["screen"], r["start"]) for r in rows}) != len(rows):
        raise ValueError("Missing or duplicate sessions or inconsistent grid markers")
    skipped = counts.pop() - len(rows)
    warning = NOTICE
    if local(next(ts for ts, index in dates if index == "0")).date() < today:
        warning += " Stale calendar heading. Sessions matched by published date."
    if skipped:
        warning += f" Skipped {skipped} unreadable sessions across the grid. Results may be partial."
    daily = [r for r in rows if r["start"][:10] == day.isoformat()]
    matches = [r for r in daily if plain(query) in plain(r["film"])]
    if not matches and skipped:
        raise ValueError(f"No confirmed matches on {day}. {warning}")
    if not matches:
        raise InputError(f"No matching sessions listed on {day}. Programme or opening unknown.")
    meta = provenance(url, OWNER, latest_data=day.isoformat())
    meta.update(venue=venue, timezone="Pacific/Auckland", grid_end=last.isoformat(), warning=warning,
                partial=bool(skipped), skipped_count=skipped,
                total=len(daily), returned=len(matches), paging_complete=True)
    return result_envelope(sorted(matches, key=lambda r: r["start"]), meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("venue", choices=VENUES)
    parser.add_argument("--date", metavar="YYYY-MM-DD", help="default today in New Zealand")
    parser.add_argument("--film", help="title substring")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url = f"{BASE}/venue/{args.venue}/"
        if args.film is not None and not plain(args.film):
            raise InputError("Use a nonblank film title")
        today = nztime.now().date()
        try:
            day = date.fromisoformat(args.date) if args.date is not None else today
        except ValueError:
            raise InputError("Use YYYY-MM-DD") from None
        if day < today or (args.date is not None and args.date != day.isoformat()):
            raise InputError("Use YYYY-MM-DD, today or later")
        page = nzfetch.fetch_text(url, allowed_hosts={"www.lighthousecinema.co.nz"}, timeout=12, max_bytes=2000000)
        data = parse(page, url, args.venue, day, (args.film or "").strip(), today)
    except (ValueError, OverflowError, OSError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"Cannot verify schedule: {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(f"{OWNER} | {url} | retrieved {meta['retrieved_at']}")
        print(meta["returned"], "of", meta["total"], "starts | Pacific/Auckland |", meta["warning"])
        for row in data["results"]:
            print(row["start"], row["screen"], row["film"], sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
