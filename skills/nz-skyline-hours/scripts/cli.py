#!/usr/bin/env python3
"""Read the Skyline opening hours cards for today in New Zealand."""
import argparse
from datetime import timedelta
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Skyline Enterprises Limited"
HOSTS = {"queenstown": "queenstown.skyline.co.nz", "rotorua": "rotorua.skyline.co.nz"}
ATTRACTIONS = {
    "queenstown": {"Gondola", "Luge", "Mountain Bike Uplift", "Stargazing",
                   "Stratosfare Restaurant & Bar", "Skyline Café & Bar"},
    "rotorua": {"Gondola", "Luge", "Hyfly Ziplines", "Mountain Bike Park", "Skyswing",
                "Stratosfare Lunch", "Stratosfare Dinner", "Market Kitchen Café",
                "Volcanic Hills Winery", "iNZpired - The Store"},
}
NOTE = ("Pacific/Auckland local hours on the dated cards only. Page update time unknown. "
        "Badges can be cached. Closed can mean outside hours. Live operation and availability unknown.")
NEXT_LINK = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=["'\s])|next(?=[\s/>]))"""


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


def parse(page, park, today):
    if "</html>" not in page or re.search(NEXT_LINK + r"""|>Load more<""", page, re.I):
        raise ValueError("Incomplete or unexpected page")
    page = re.sub(r"<(script|style|svg|noscript)\b.*?</\1>", "", page, flags=re.S | re.I)
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    heading = re.findall(r'_todayAtTitle">Today at Skyline ([^<]+)</h2>\s*<p>([^<]+)</p>', page)
    if len(heading) != 1 or plain(heading[0][0]) != park:
        raise ValueError("Missing or wrong park")
    day = heading[0][1]
    for listed in (today, today - timedelta(days=1)):
        if day in (listed.strftime("%A %d %B"), f"{listed:%A} {listed.day} {listed:%B}"):
            break
    else:
        raise ValueError("Skyline date does not match today or yesterday in New Zealand")
    cards = re.split(r'<div class="[^"]*_openHoursCard\b[^"]*">', page)[1:]
    names = {plain(title) for title in ATTRACTIONS[park]}
    if (len(cards) != len(names) or page.count('_attractionTitle"') > len(names)
            or page.count('_openHours"') > len(names) or '_viewAllLink"' not in cards[-1]):
        raise ValueError("Incomplete or changed attraction list")
    rows, skipped, seen = [], [], set()
    for number, card in enumerate(cards, 1):
        title = re.match(r'\s*<h5 class="[^"]*_attractionTitle">([^<]+)</h5>', card)
        if not title or not plain(title[1]) or "\ufffd" in title[1]:
            skipped.append(f"Card {number} (unreadable title)")
            continue
        if plain(title[1]) not in names - seen:
            raise ValueError("Unknown or duplicate attraction")
        name = " ".join(html.unescape(title[1]).split())
        seen.add(plain(name))
        entry = re.match(
            r'\s*<div class="[^"]*_parkCurrentStatus">\s*<h6 class="[^"]*_openStatus">([^<]+)</h6>\s*'
            r'<p class="[^"]*_openHours">((?:[^<]|<br\s*/?>)+)</p>\s*</div>\s*</div>', card[title.end():])
        if not entry:
            skipped.append(name)
            continue
        badge, hours = (" ".join(html.unescape(re.sub(r"<br\s*/?>", " ", v)).split()) for v in entry.groups())
        # Accept the site's overnight 0:15am and complete split shifts.
        clock = r"\b(?:(?:0?[1-9]|1[0-2]):[0-5]\d\s*[ap]m|00?:[0-5]\d\s*am)\b"
        ranges = re.findall(rf"{clock}\s*(?:[-\u2010-\u2015\u2212]|to|until)\s*{clock}", hours, re.I)
        # Count even incomplete times so a good first shift cannot mask a broken second one.
        times = re.findall(r"\b\d+:\d+", hours)
        closed = re.match(r"closed\b", hours, re.I)
        if (not badge or "\ufffd" in badge + hours or len(times) != len(re.findall(clock, hours, re.I))
                or (not closed and (not ranges or len(times) != 2 * len(ranges)))):
            skipped.append(name)
            continue
        rows.append(dict(attraction=name, published_hours=hours, page_badge=badge))
    if not rows:
        raise ValueError("No verifiable attraction hours")
    notes = NOTE
    if park == "queenstown":
        visible = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", page)).split())
        info = re.findall(r"Important Information (Gondola: .*? Skyline Caf[ée] & Bar: .*?) Sign up to", visible)
        if len(info) != 1 or "\ufffd" in info[0] or "last run" not in info[0] or "latest seating" not in info[0]:
            raise ValueError("Missing Queenstown closing time explanation")
        notes += " " + info[0]
    if listed != today:
        notes = "Yesterday's board. Today's hours and status unknown. " + notes
    return rows, day, notes, listed, skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("park", type=plain, choices=HOSTS)
    parser.add_argument("--json", action="store_true")
    url = "https://rotorua.skyline.co.nz/opening-hours/"
    try:
        args = parser.parse_args(argv)
        url = "https://" + HOSTS[args.park] + "/opening-hours/"
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOSTS[args.park]}, timeout=15, max_bytes=1_500_000)
        if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
            raise ValueError("Unexpected redirect from the requested page")
        page = raw.decode("utf-8")
        today = nztime.now().date()
        rows, day, notes, listed, skipped = parse(page, args.park, today)
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"Cannot verify today's hours: {exc}", None
    else:
        meta = provenance(url, OWNER, licence="Copyright " + OWNER, latest_data=day)
        meta.update(park=args.park, local_date=listed.isoformat(), timezone="Pacific/Auckland",
                    notice=notes, total=len(rows) + len(skipped), returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"Skyline {args.park.title()} | {day} | {listed} | {len(rows)} cards")
            print(notes)
            if skipped:
                print("Skipped", len(skipped), *skipped, sep=" | ")
            for row in rows:
                print("{attraction} | {published_hours} | page badge {page_badge}".format(**row))
            print(url, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(f"{url} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
