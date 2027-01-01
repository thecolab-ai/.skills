#!/usr/bin/env python3
"""Read one day of the Les Mills New Zealand public group fitness timetable."""
import html
import unicodedata
import argparse
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

HOST = "www.lesmills.co.nz"
BASE = "https://" + HOST + "/API/TimetablePage/"
CLUBS = BASE + "GetTimetableClubs"
OWNER = "Les Mills New Zealand Ltd"
NOTE = ("Timetable only, including earlier starts. Changes, opening hours and availability unknown. "
        "Identical listings grouped. Personal non-commercial use only.")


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


def same_request(url, final):
    expected, actual = urlsplit(url), urlsplit(final)
    return (actual.scheme == expected.scheme and actual.netloc == expected.netloc
            and actual.path.removesuffix("/") == expected.path.removesuffix("/")
            and parse_qs(actual.query, keep_blank_values=True) == parse_qs(expected.query, keep_blank_values=True))


def fetch_json(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=True, accept="application/json,*/*", **options)
    if not same_request(url, final):
        raise ValueError("Unexpected destination for requested feed")
    return json.loads(raw.decode("utf-8"))


def fetch(url):
    data = fetch_json(url, allowed_hosts=[HOST], timeout=12, max_bytes=1_500_000)
    if data["success"] is not True or not isinstance(data["responseData"], dict):
        raise ValueError("Timetable request unsuccessful")
    result = data["responseData"]
    if any(k in container for container in (data, result)
           for k in ("next", "page", "hasMore", "totalPages", "nextPage")):
        raise ValueError("Unexpected timetable pagination")
    if any(container.get(k) for container in (data, result) for k in ("message", "error", "errors")):
        raise ValueError("Unexpected timetable message")
    return result


def required(row, key):
    value = row[key]
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or invalid " + key)
    return value.strip()


def identify(clubs, query, skipped):
    if not isinstance(clubs, list):
        raise ValueError("Invalid club list")
    names = {}
    codes = set()
    for pos, club in enumerate(clubs, 1):
        try:
            name, code = required(club, "clubName"), required(club, "crmClubCode")
            if not plain(name) or not re.fullmatch("[0-9]+", code):
                raise ValueError("Invalid club")
        except (ValueError, KeyError, TypeError):
            skipped.append(describe(club, "clubName", pos))
            continue
        if plain(name) in names or code in codes:
            raise ValueError("Duplicate or invalid club")
        codes.add(code)
        names[plain(name)] = (name, code)
    if not names:
        raise ValueError("Empty club list")
    if plain(query) not in names:
        if skipped:
            raise ValueError("Incomplete club list. Skipped " + ", ".join(skipped))
        raise Invalid("Choose a listed club: " + ", ".join(n for n, _ in names.values()))
    return names[plain(query)]


def describe(row, key, pos):
    label = row.get(key) if isinstance(row, dict) else None
    return f"#{pos} ({label.strip()})" if isinstance(label, str) and label.strip() else f"#{pos}"


def instructor(card, key):
    value = card.get(key)
    return (value.strip() or None) if isinstance(value, str) else None


def read_cards(data, name, code, today):
    club, = data["clubs"]
    if (club["clubName"], club["crmClubCode"]) != (name, code):
        raise ValueError("Timetable does not match club")
    days = [datetime.strptime(d["date"], "%d %b %Y").date() for d in data["weekdays"]]
    if not days or any(b - a != timedelta(days=1) for a, b in zip(days, days[1:])):
        raise ValueError("Missing or nonconsecutive timetable dates")
    cards = data["cards"]
    if not isinstance(cards, list):
        raise ValueError("Missing timetable cards")
    groups = {}
    skipped = []
    for pos, card in enumerate(cards, 1):
        try:
            if (card["clubName"], card["crmClubCode"]) != (name, code) or card["status"] is not None:
                raise ValueError("Unexpected class status or club")
            day = datetime.strptime(card["startDate"], "%d %b %Y").date()
            start = datetime.strptime(card["startDateTime"], "%d %b %Y %H:%M")
            clock = datetime.strptime(required(card, "displayStartTime"), "%I:%M %p").time()
            if (day not in days or day != start.date() or start.time() != clock
                    or start.strftime("%H:%M") != card["startTime"]):
                raise ValueError("Inconsistent start time")
            minutes = card["durationMins"]
            if type(minutes) is not int or minutes <= 0:
                raise ValueError("Invalid class duration")
            room = card.get("siteName")
            if isinstance(room, str):
                room = room.strip()
            key = (day.isoformat(), card["startTime"], required(card, "className"),
                   required(card, "siteName") if room else None, minutes,
                   instructor(card, "mainInstructorName"), instructor(card, "secondaryInstructorName"))
            groups[key] = groups.get(key, 0) + 1
        except (ValueError, KeyError, TypeError):
            skipped.append(pos)
    if cards and not groups:
        raise ValueError("No readable timetable cards")
    warning = NOTE
    if days[0] != today:
        warning += f" Timetable starts {days[0]}, not today. Check for changes."
    if skipped:
        labels = [describe(cards[pos - 1], "className", pos) for pos in skipped]
        warning += f" Skipped {len(skipped)} unreadable cards: " + ", ".join(labels) + "."
    return days, groups, warning, skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("club", help="full club name, e.g. Auckland City, Dunedin or Hutt City")
    parser.add_argument("--date", default="today", help="today, tomorrow or YYYY-MM-DD")
    parser.add_argument("--search", help="part of the displayed class name")
    parser.add_argument("--json", action="store_true")
    url = CLUBS
    try:
        args = parser.parse_args(argv)
        if not plain(args.club) or (args.search is not None and not plain(args.search)):
            raise Invalid("Supply non-empty club and class filters")
        today = datetime.now(NZ).date()
        target = {"today": today, "tomorrow": today + timedelta(days=1)}.get(args.date)
        if target is None:
            try:
                target = date.fromisoformat(args.date)
            except ValueError:
                raise Invalid("Use today, tomorrow or YYYY-MM-DD")
            if args.date != target.isoformat() or not 0 <= (target - today).days <= 8:
                raise Invalid(f"Use YYYY-MM-DD from {today} through {today + timedelta(days=8)}")
        skipped_clubs = []
        name, code = identify(fetch(CLUBS)["clubs"], args.club.strip(), skipped_clubs)
        url = BASE + "GetTimetableCards?" + urlencode(dict(searchClubCodes=code,
                                                           searchClassCodes="", searchTrainerNames=""))
        timetable = fetch(url)
        days, groups, warning, skipped = read_cards(timetable, name, code, today)
        if skipped_clubs:
            warning += f" Skipped {len(skipped_clubs)} unreadable clubs: " + ", ".join(skipped_clubs) + "."
        if target not in days:
            raise ValueError(f"{target} outside published timetable {days[0]} to {days[-1]}. {warning}")
        term = plain(args.search).replace(" ", "")
        rows = [dict(date=d, start=t, class_name=c, room=r, duration_minutes=m, source_cards=n,
                     main_instructor=main_name, secondary_instructor=second_name)
                for (d, t, c, r, m, main_name, second_name), n in sorted(groups.items(), key=lambda item: item[0][:3])
                if d == str(target) and term in plain(c).replace(" ", "")]
        if not rows:
            if skipped:
                raise ValueError(f"No confirmed matches on {target}. {warning}")
            if any(key[0] == str(target) for key in groups):
                raise Invalid(f"No matching listings at {name} on {target}. Availability unknown.")
            # A blank day is meaningful only on the complete club calendar.
            times = timetable.get("collapseTimes")
            if (len(days) not in (8, 9) or set(timetable) != {"clubs", "weekdays", "collapseTimes", "cards"}
                    or not isinstance(times, list) or bool(times) != bool(groups)):
                raise ValueError("Unconfirmed empty timetable")
            for period in times:
                required(period, "name")
                datetime.strptime(required(period, "startTime"), "%H:%M")
            warning += f" No classes listed on {target}. Availability unknown."
        meta = provenance(url, OWNER, latest_data=str(days[-1]), licence="Personal non-commercial use only")
        meta.update(club=name, date=str(target), first_date=str(days[0]), timezone="Pacific/Auckland",
                    listed_cards=sum(groups.values()) + len(skipped), skipped=skipped, skipped_count=len(skipped),
                    skipped_clubs=skipped_clubs, distinct_listings=len(groups), matches=len(rows),
                    paging_complete=True, partial=True, warning=warning)
        result = result_envelope(rows, meta)
    except (ValueError, KeyError, TypeError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = ("network error: " if code in (4, 5) else "") + str(exc)
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"© {OWNER} | {name} | {target} Pacific/Auckland | {url} retrieved {meta['retrieved_at']}")
        print(f"{len(rows)} matches | {len(groups)} distinct listings from {meta['listed_cards']} cards "
              f"on one timetable {days[0]} to {days[-1]} | {warning}")
        for r in rows:
            repeat = f" ({r['source_cards']} identical cards)" if r["source_cards"] > 1 else ""
            names = ", ".join(filter(None, (r["main_instructor"], r["secondary_instructor"])))
            print(f"{r['start']}  {r['class_name']}  {r['duration_minutes']} min  {r['room'] or ''} {names}{repeat}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
