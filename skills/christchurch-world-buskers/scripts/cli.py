#!/usr/bin/env python3
"""Search one day of the 2027 World Buskers Festival in Christchurch."""
import unicodedata
import argparse
import html
import json
import re
import sys
from urllib.parse import parse_qsl, urlsplit
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SITE = "https://www.worldbuskersfestival.co.nz/"
BASE = SITE + "timetable/"
OWNER = "World Buskers Festival"
NOTE = ("Published programme only. Changes, cancellations, ticket requirements and availability unknown. "
        "©2026 ChristchurchNZ. Personal non-commercial use only.")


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


def fold(text):
    return plain(text)


def guide_types(page):
    # The guide is grouped differently from the list. Only use a type when
    # every guide card for this show and venue agrees.
    types = {}
    times = {}
    for card in re.findall(r'<article class="timetable-card[^"]*">(.*?)</article>', page, re.S):
        shows = re.findall(r'<a href="([^"]+)" class="timetable-card__title timetable-stretched">', card)
        venues = re.findall(r'<a href="([^"]+)" class="timetable-venue">', card)
        if len(shows) == len(venues) == 1:
            labels = re.findall(r'<span class="timetable-card__type">([^<]+)</span>', card)
            label = html.unescape(labels[0]).strip() if len(labels) == 1 else None
            if label == "Ticketed – Book now":
                label = "Ticketed"
            key = (shows[0], venues[0])
            # Free cards often give the time only in the button's accessible label.
            starts = re.findall(r'<span class="timetable-card__time">(.*?)</span>', card, re.S)
            starts += re.findall(r'aria-label="Save [^"]+ (\d+\.\d\d [ap]m) to my programme"', card)
            printed = {start.strip() for start in starts}
            if len(printed) > 1:
                label = None
            types.setdefault(key, set()).add(label)
            times.setdefault(key, set()).update(printed)
    return {key: (next(iter(values)), times[key]) for key, values in types.items()
            if len(values) == 1 and values <= {"Ticketed", "Busker/Free"}}


def performance(row, day, types):
    (stamp, label), = re.findall(r'<time class="timetable-row__time" datetime="([^"]+)">([^<]+)</time>', row)
    dt = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S")
    if dt.date() != day or dt.second or dt.strftime("%I.%M %p").lower().lstrip("0") != label.strip():
        raise ValueError("Printed time and timestamp disagree with selected day")
    (url, name), = re.findall(r'<a href="([^"]+)" class="timetable-row__title timetable-stretched">([^<]+)</a>', row)
    (link, venue), = re.findall(r'<a href="([^"]+)" class="timetable-venue timetable-venue--large">([^<]+)</a>', row)
    if (not re.fullmatch(re.escape(SITE) + r"performance/[a-z0-9-]+/", url)
            or not re.fullmatch(re.escape(SITE) + r"venue/[a-z0-9-]+/", link)
            or not html.unescape(name).strip() or not html.unescape(venue).strip()):
        raise ValueError("Unrecognised show or venue")
    category, times = types.get((url, link), (None, None))
    return dict(start=dt.replace(tzinfo=NZ).isoformat(), name=html.unescape(name).strip(),
                venue=html.unescape(venue).strip(), show_url=url, venue_url=link,
                show_type=category if not times or label.strip() in times else None)


def parse(page, day, skipped):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    if "</html>" not in page or "\ufffd" in page or re.search(r"""rel=['"]next|load more""", page, re.I):
        raise ValueError("Incomplete or paginated festival timetable")
    buttons = re.findall(r'(<button [^>]*class="timetable-day"[^>]*aria-pressed="true"[^>]*>)(.*?)</button>', page, re.S)
    (button, chosen), = buttons
    expected_date = day.strftime("%Y%m%d")
    if (re.findall(r'\svalue="([^"]*)"', button) != [expected_date]
            or any(value != expected_date for value in re.findall(r'\sdata-date="([^"]*)"', button))):
        raise ValueError("Selected button and requested day disagree")
    date_label = day.strftime("%A %d %B %Y")
    day_total, = re.findall(r'data-timetable-day-label>\s*' + date_label + r', (\d+) shows?\s*</span>', chosen)
    count, = re.findall(r'<p class="timetable-count"[^>]*>\s*(\d+) performances? match(?:es)? your selection\s*</p>', page)
    section, = re.findall(r'<ul class="timetable-list"[^>]*>(.*?)</ul>', page, re.S)
    rows = re.findall(r'<li class="timetable-row">(.*?)</li>', section, re.S)
    if not rows and (section.strip() or re.search(r"unable to load|failed to load|unavailable|timetable-row__", page, re.I)):
        raise ValueError("Unverified empty timetable")
    if count != day_total or len(rows) != int(count) or section.count("<li") != len(rows):
        raise ValueError("Unexpected programme content or conflicting show counts")
    types = guide_types(page)
    shows = []
    for position, row in enumerate(rows, 1):
        try:
            shows.append(performance(row, day, types))
        except ValueError:
            title = re.search(r'class="timetable-row__title timetable-stretched">([^<]+)</a>', row)
            name = html.unescape(title[1]).strip() if title else ""
            skipped.append(f"{position} {name}".strip())
    if rows and not shows:
        raise ValueError("No verifiable performances")
    if len({(r["start"], r["show_url"], r["venue_url"]) for r in shows}) != len(shows):
        raise ValueError("Duplicate performance on timetable")
    return shows


def fetch_page(url):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False,
                                       allowed_hosts=["www.worldbuskersfestival.co.nz"], timeout=14, max_bytes=1500000)
    actual, expected = urlsplit(final), urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(actual.query, keep_blank_values=True) if not k.startswith("utm_")]
    if (actual.hostname != expected.hostname or actual.path.rstrip("/") != expected.path.rstrip("/")
            or query != parse_qsl(expected.query)):
        raise ValueError("Redirect changed the requested festival date")
    return raw.decode("utf-8", "replace")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("date", help="2027-01-21 to 2027-01-31, Christchurch time")
    parser.add_argument("--show", help="part of show name")
    parser.add_argument("--venue", help="part of venue or pitch name")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"2027-01-(?:2[1-9]|3[01])", args.date):
            raise Invalid("Supply a festival day from 2027-01-21 to 2027-01-31")
        if any(s is not None and not fold(s.strip()) for s in (args.show, args.venue)):
            raise Invalid("Enter nonempty search terms")
        day = datetime.fromisoformat(args.date).date()
        url = BASE + "?date=" + day.strftime("%Y%m%d")
        page = fetch_page(url)
        skipped = []
        shows = parse(page, day, skipped)
        total = len(shows) + len(skipped)
        warning = NOTE
        if skipped:
            warning += f" Skipped {len(skipped)} unverifiable performances ({', '.join(skipped)})."
        rows = [r for r in shows if fold((args.show or "").strip()) in fold(r["name"])
                and fold((args.venue or "").strip()) in fold(r["venue"])]
        if not rows and skipped:
            raise ValueError("Cannot verify a match on this incomplete day. " + warning)
        if not total:
            warning += " No performances listed. Programme unknown."
        elif not rows:
            raise Invalid("No matching performance on the selected festival day")
        meta = provenance(url, OWNER, latest_data=args.date)
        if skipped:
            meta.update(skipped_count=len(skipped), skipped=skipped)
        meta.update(day=args.date, time_zone="Pacific/Auckland", total=total, returned=len(rows),
                    paging_complete=True, partial=True, warning=warning, past_day=day < datetime.now(NZ).date())
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify festival timetable: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(OWNER, url, "retrieved", meta["retrieved_at"])
        print(f"{len(rows)}/{total} performances | Pacific/Auckland", "(past day)" if meta["past_day"] else "")
        print(meta["warning"])
        for r in rows:
            print(r["start"], r["name"], r["venue"], r["show_type"] or "Type unknown",
                  r["show_url"], r["venue_url"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
