#!/usr/bin/env python3
"""Check Clubs New Zealand tournament dates for members."""
import unicodedata
import argparse
import html
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SITE = "https://www.clubsnz.org.nz"
URL = SITE + "/tournaments"
OWNER = "Clubs New Zealand"
NOTE = ("© Clubs New Zealand. For member benefit only. No personal gain or resale. "
        "Calendar only. Venue, status, completeness and update date unknown.")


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


def clean(text):
    return " ".join(html.unescape(text).split())


def dates(label):
    parts = label.split(" - ")
    if len(parts) not in (1, 2):
        raise ValueError("Unexpected tournament dates")
    end = datetime.strptime(parts[-1], "%d %B %Y").date()
    if parts[0].isdigit():
        start = end.replace(day=int(parts[0]))
    else:
        start = datetime.strptime(parts[0], "%d %B %Y").date()
    if end < start:
        raise ValueError("Reversed dates")
    return start.isoformat(), end.isoformat()


def parse(page):
    if (f'rel="canonical" href="{URL}"' not in page or "</html>" not in page or "\ufffd" in page
            or re.search("page-numbers|load more", page, re.I)):
        raise ValueError("Incomplete or unexpected tournament page")
    empty_page.no_next_page(page)
    cards = re.findall(r'<a href="(/tournaments/([a-z0-9-]+)/tournament/[a-z0-9-]+)" '
                       r'class="tournament-(month|sport)-item">(.*?)</a>', page, re.S)
    if not cards or any(len(cards) != page.count(marker) for marker in
                        ("tournament-item-date", "tournament-item-title", "/tournament/")):
        raise ValueError("Missing or incomplete tournament listings")
    monthly, grouped = {}, {}
    for link, sport, view, body in cards:
        title, = re.findall(r'class="tournament-item-title">([^<]+)</strong>', body)
        (label, host), = re.findall(r'class="tournament-item-date">([^<]+)</strong> - ([^<]+)</span>', body)
        if not all(map(clean, (title, label, host))):
            raise ValueError("Empty tournament field")
        table = monthly if view == "month" else grouped
        if link in table:
            raise ValueError("Duplicate tournament link")
        table[link] = dict(title=clean(title), sport=sport, dates=clean(label), club=clean(host), url=SITE + link)
    if monthly.keys() != grouped.keys():
        raise ValueError("Monthly and sport views list different tournaments")
    for key, row in monthly.items():
        other = grouped[key]
        if (row["dates"] != other["dates"] or row["club"] != other["club"]
                or row["title"].removeprefix("Clubs New Zealand ") != other["title"].removeprefix("Clubs New Zealand ")):
            raise ValueError("Conflicting tournament listings")
        row["start_date"], row["end_date"] = dates(row["dates"])
    return list(monthly.values())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--sport", help="Exact sport from the listing link, e.g. golf or indoor-bowls")
    parser.add_argument("--club", help="Part of the listed club's name")
    parser.add_argument("--on", help="NZ calendar date, YYYY-MM-DD")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if not (args.sport or args.club or args.on):
            raise Invalid("Choose a sport, club or day")
        if any(value is not None and not plain(value) for value in (args.club, args.sport)):
            raise Invalid("Enter nonblank filters")
        today = datetime.now(NZ).date().isoformat()
        if args.on is not None:
            try:
                if date.fromisoformat(args.on).isoformat() != args.on or args.on < today:
                    raise ValueError
            except ValueError:
                raise Invalid("Use YYYY-MM-DD for today or later (NZ)") from None
        page = nzfetch.fetch_text(url, allowed_hosts=["www.clubsnz.org.nz"], timeout=14, max_bytes=850000, same_page=True)
        listed = parse(page)
        if max(r["end_date"] for r in listed) < today:
            raise ValueError("Calendar contains only past dates")
        sport = plain(args.sport)
        sports = sorted({r["sport"] for r in listed})
        if sport and sport not in map(plain, sports):
            raise Invalid("No such listed sport. Current labels include " + ", ".join(sports))
        rows = [r for r in listed if r["end_date"] >= today and (not sport or sport == plain(r["sport"]))
                and (not args.club or plain(args.club) in plain(r["club"]))
                and (not args.on or r["start_date"] <= args.on <= r["end_date"])]
        if not rows:
            raise Invalid("No matching upcoming tournament in this public calendar")
        meta = provenance(url, OWNER, latest_data=max(r["end_date"] for r in rows), licence="© Clubs New Zealand")
        meta.update(listed=len(listed), returned=len(rows), paging_complete=True, partial=True,
                    warning=NOTE, time_zone="Pacific/Auckland", as_of=today)
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify tournament calendar: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']} | {len(rows)}/{len(listed)} | Pacific/Auckland")
        print(NOTE)
        for r in rows:
            print(r["title"], r["dates"], r["club"], r["sport"], r["url"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
