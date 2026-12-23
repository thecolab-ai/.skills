#!/usr/bin/env python3
"""Read one day of published Wallis cinema sessions."""
import argparse
from datetime import datetime, timedelta
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

BASE = "https://wallis.com.au/sessions/"
OWNER = "Wallis Entertainment"
TERMS = "General information only. No open licence stated. https://wallis.com.au/terms-of-use/"
VENUES = ("Mitcham", "Mt Barker", "Noarlunga", "Piccadilly", "Glenelg", "Mildura")
NO_FILMS = "No more films scheduled for the selected day"
NOTE = ("Published listings only. Venue local times assumed. Dates and times may change without notice. "
        "Completeness, unlisted features and seat availability unknown.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def normal(text):
    return " ".join(text.casefold().replace("’", "'").split())


class Listings(HTMLParser):
    """Match each visible clock and its feature labels to a dated link."""

    def __init__(self, day):
        super().__init__()
        self.day = day
        self.rows = []
        self.venue = self.film = self.field = self.pending = None
        self.last_card_start = None
        self.nav_label = ""
        self.clocks = self.details = self.cards = self.headings = 0
        self.finished = self.closed = self.no_films = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag == "a" and a.get("href") == BASE + "?d=2":
            self.field = "nav"
        elif "session-cinema-title" in classes:
            self.venue = a.get("id")
            self.film = None
        elif "session-movie" in classes:
            if self.last_card_start == len(self.rows):
                raise ValueError("Film card without sessions")
            self.last_card_start = len(self.rows)
            self.cards += 1
            self.film = None
        elif "session-movie-title" in classes:
            self.headings += 1
            self.field = "film"
            self.film = ""
        elif "session-date-wrapper" in classes:
            self.details += 1
        elif "booking-link" in classes:
            if tag != "a" or self.pending is not None or not self.film or self.finished:
                raise ValueError("Unexpected session link layout")
            venue = a.get("data-cinema")
            title = (a.get("data-title") or "").strip()
            if (venue not in VENUES or venue.lower().replace(" ", "-") != self.venue
                    or not title or normal(title) != normal(self.film)):
                raise ValueError("Missing or conflicting cinema or film")
            if a.get("data-session-date") != self.day.isoformat():
                raise ValueError("Unexpected session date. The page may be stale or the day may have changed")
            self.pending = a
            self.rows.append(dict(cinema=venue, film=title, date=self.day.isoformat(), time=None,
                                  zone="Australia/Melbourne" if venue == "Mildura" else "Australia/Adelaide",
                                  labels=[]))
        elif "session-time" in classes:
            if not self.pending or self.rows[-1]["time"] is not None:
                raise ValueError("Unmatched session clock")
            self.field = "time"
            self.clocks += 1
        elif "attribute-icon" in classes or (tag == "img" and any(c.endswith("-strip") for c in classes)):
            label = (a.get("title") or "").strip()
            if not self.rows or not label or self.details != len(self.rows):
                raise ValueError("Unmatched session feature")
            if label not in self.rows[-1]["labels"]:
                self.rows[-1]["labels"].append(label)
        elif "icon-row" in classes:
            self.finished = True

    def handle_data(self, text):
        if "no more films scheduled" in text.casefold():
            if self.finished or not self.nav_label or normal(text) != normal(NO_FILMS):
                raise ValueError("Unexpected Wallis schedule notice")
            self.no_films = True
        if self.field == "nav":
            self.nav_label += text
        elif self.field == "film":
            self.film += text
        elif self.field == "time" and text.strip():
            clock = datetime.strptime(text.strip(), "%I:%M%p")
            stamp = self.pending.get("data-time") or ""
            if (stamp not in [prefix + clock.strftime("%I:%M%p") for prefix in
                              (self.day.strftime("%a %b %d "), self.day.strftime("%a %b ") + f"{self.day.day} ")]
                    or self.pending.get("data-session-time") != clock.strftime("%H:%M%p")):
                raise ValueError("Conflicting session times")
            self.rows[-1]["time"] = clock.strftime("%H:%M")
            self.field = None

    def handle_endtag(self, tag):
        if tag == "a" and self.field == "nav":
            self.field = None
        if tag == "h4" and self.field == "film":
            self.field = None
        if tag == "a" and self.pending:
            if not self.rows[-1]["time"]:
                raise ValueError("Missing visible session time")
            self.pending = None
        if tag == "html":
            self.closed = True


def parse(page, day, offset=0):
    parser = Listings(day)
    parser.feed(page)
    parser.close()
    if not parser.closed or not parser.finished:
        raise ValueError("Incomplete session page or changed layout")
    if parser.no_films and not (parser.rows or parser.cards or parser.headings or parser.details):
        # Today and Tomorrow have no dates. Day two is the first dated navigation link.
        anchor = day + timedelta(days=2 - offset)
        if parser.nav_label.strip() not in (anchor.strftime("%a %d %b"), f"{anchor:%a} {anchor.day} {anchor:%b}"):
            raise ValueError("Missing or stale Wallis schedule date")
        return []
    if (parser.pending or not parser.rows or parser.no_films or parser.last_card_start == len(parser.rows)
            or not parser.details == parser.clocks == len(parser.rows)
            or not 0 < parser.cards == parser.headings <= len(parser.rows)):
        raise ValueError("Missing or incomplete Wallis session listings")
    return parser.rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--day", type=int, default=0, choices=range(7), help="days from today in Adelaide")
    parser.add_argument("--cinema", type=str.title, choices=VENUES)
    parser.add_argument("--film", help="title contains this text")
    parser.add_argument("--json", action="store_true")
    source = BASE
    try:
        args = parser.parse_args(argv)
        title = normal(args.film or "")
        if args.film is not None and not title:
            raise InputError("--film must not be blank")
        source += f"?d={args.day}"
        page = nzfetch.fetch_text(source, allowed_hosts={"wallis.com.au"}, timeout=16, max_bytes=2000000)
        now = datetime.now(ZoneInfo("Australia/Adelaide"))
        day = now.date() + timedelta(days=args.day)
        rows = parse(page, day, args.day)
        found = [r for r in rows if (not args.cinema or r["cinema"] == args.cinema) and title in normal(r["film"])]
        meta = provenance(source, OWNER, licence=TERMS, latest_data=day.isoformat(), retrieved_at=now.isoformat())
        meta.update(latest_data_kind="listed session date", total_sessions=len(rows), matched_sessions=len(found),
                    paging_complete=True, note=NOTE)
        if not rows:
            meta.update(latest_data_kind="selected day", note=f"{NO_FILMS}. {NOTE}")
            data = result_envelope([], meta)
        elif found:
            data = result_envelope(sorted(found, key=lambda r: (r["cinema"], r["time"], r["film"])), meta)
        else:
            data = error_envelope(2, "No matching listed sessions. Schedule unknown", meta)
    except (ValueError, nzfetch.FetchError, ZoneInfoNotFoundError) as exc:
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Wallis unavailable: {exc}. Some cloud requests time out. Try a home connection."
        elif isinstance(exc, ZoneInfoNotFoundError):
            code, message = 3, "System time zone data for Australia/Adelaide is required"
        else:
            code = 2 if isinstance(exc, InputError) else 6
            message = str(exc)
        data = error_envelope(code, message, provenance(source, OWNER, licence=TERMS),
                              retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} · {source} · retrieved {meta['retrieved_at']}")
        print(f"{day} · {len(found)} of {len(rows)} sessions on one page. {meta['note']}")
        for row in data["results"]:
            labels = " · ".join(row["labels"])
            print(f"{row['cinema']} · {row['time']} {row['zone']} · {row['film']}" + (f" · {labels}" if labels else ""))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
