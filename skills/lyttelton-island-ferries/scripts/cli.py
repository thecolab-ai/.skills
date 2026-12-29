#!/usr/bin/env python3
"""Read the Black Cat Cruises island ferry fare and schedule panels."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

HOST = "www.blackcat.co.nz"
BASE = f"https://{HOST}/islands/"
PATHS = {"quail": "quail-island-adventures/", "ripapa": "ripapa-island/"}
TITLES = {"quail": "Quail Island (Ōtamahua)", "ripapa": "Ripapa Island"}
TIME = r"\b(?:[1-9]|1[0-2]):[0-5]\d [ap]m\b"
DATE = r"\w+ \d{1,2} [A-Za-z]+ \d{4}"
NOTE = ("Published timetable only. Availability, cancellations and fare validity unknown. "
        "Use return pricing only where labelled. Do not infer per-leg prices.")
# HTML rel is a space-separated list of link types.
PAGING = re.compile(
    r"""(?<![\w-])rel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])"""
    r"""|\bhref\s*=\s*["']?[^"'<>\s]*[?&](?:amp;)?page=\d""", re.I
)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=10, max_bytes=750_000)
    target = urlsplit(final)
    source = urlsplit(url)
    if (target.scheme != source.scheme or target.hostname != source.hostname or target.query
            or target.path.removesuffix("/") != source.path.removesuffix("/")):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split()).replace(" .", ".")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def island_name(value):
    name = plain(value)
    if name == plain(TITLES["quail"]):
        return "quail"
    name = name.removesuffix(" island")
    return "quail" if name == "otamahua" else name


def fares(raw, skipped):
    parts = re.split(r"</span>|<br\s*/?>", raw)
    rows = []
    seen = set()
    for part in filter(None, map(clean, parts)):
        m = re.fullmatch(r"(.+?)\s+[-‐‑‒–—―−]\s+(Free|\$[1-9]\d*(?:\.\d\d)?)", part)
        label = plain(m[1]) if m else ""
        category = label.partition(" ")[0]
        if category not in ("adult", "child", "under") and label != "family return":
            skipped.append("Fare " + part)
            continue
        require(category not in seen, "Duplicate passenger category")
        seen.add(category)
        rows.append({"passenger": m[1], "price": m[2]})
    require(rows and len(rows) + len(skipped) >= 4, "Missing fare panel or passenger categories")
    return rows


def items(raw):
    lines = re.findall(r"<li>(.*?)</li>", raw, re.S)
    require(len(lines) == raw.count("<li") == raw.count("</li>") and all(map(clean, lines)),
            "Incomplete list")
    return list(map(clean, lines))


def checked_departure(line, skipped, dates=None):
    """Check normal times separately so an extra cannot mask a missing departure."""
    base, sep, extra = line.partition(" (plus an extra ")
    parts = base.split(" / " if dates is None else " and ")
    if not all(re.search(TIME, part) for part in parts):
        skipped.append("Sailing " + line)
        return None
    if dates is not None:
        require(all(label in dates for label in re.findall(DATE, base)) and "extra" not in base.lower(),
                "Unverified extra sailing date")
    if sep:
        valid = re.match(TIME, extra)
        if dates is not None:
            match = re.fullmatch(TIME + r" sailing on (" + DATE + r")\)", extra)
            valid = match and match[1] in dates
        if not valid:
            skipped.append("Extra sailing " + extra.rstrip(")"))
            return base
    return line


def ripapa_dates(lines, skipped):
    require(lines[0].startswith("Operating Dates: ") and lines[1].startswith("Departure Times: ")
            and lines[2].startswith("Private Charters"), "Missing summer sailing details")
    labels = re.split(r", (?:and )?| and ", lines[0].removeprefix("Operating Dates: "))
    dates, valid = [], []
    for label in labels:
        try:
            require(re.fullmatch(DATE, label), "Unrecognised sailing date")
            day = datetime.strptime(label, "%A %d %B %Y").date()
            require(day.strftime("%A") == label.split()[0], "Weekday mismatch")
        except ValueError:
            skipped.append("Operating date " + label)
            continue
        dates.append(day)
        valid.append(label)
    require(dates and dates == sorted(set(dates)), "Missing, unordered or duplicate schedule")
    if len(valid) != len(labels):
        lines[0] = "Operating Dates: " + ", ".join(valid)
    lines[1] = checked_departure(lines[1], skipped, valid)
    require(lines[1], "Missing regular Ripapa departures")
    return [day.isoformat() for day in dates]


def travel_details(page, island):
    details = {}
    questions = {
        "Where do the Black Cat Lyttelton services depart from?": "departure_faq",
        "Is there parking available at the Lyttelton wharf?": "parking_faq",
    }
    for question, key in questions.items():
        answers = re.findall(re.escape(question) + r'</h3>\s*<div class="rank-math-answer ">\s*<p>(.*?)</p>',
                             page, re.S)
        if len(answers) == 1 and clean(answers[0]):
            details[key] = clean(answers[0])
    if island == "quail":
        highlights = re.findall(r"<h2>Tour Highlights</h2>\s*<p>(.*?)</p>", page, re.S)
        minutes = set(re.findall(r"\b(\d+) minute ferry crossing from lyttelton", plain(clean(" ".join(highlights)))))
        if len(minutes) == 1:
            details["crossing_minutes"] = int(minutes.pop())
    else:
        notes = re.findall(r"<li><strong>Trip Duration:</strong>(.*?)</li>", page, re.S)
        if len(notes) == 1:
            details["duration_note"] = clean(notes[0])
    return details


def parse(page, island, now):
    url = BASE + PATHS[island]
    require("</html>" in page and "\ufffd" not in page and
            re.findall(r'<link rel="canonical" href="([^"]+)"', page) == [url]
            and not PAGING.search(page), "Wrong, paged or incomplete ferry page")
    stamps = set(re.findall(r'"dateModified":"([^"]+)"', page))
    require(len(stamps) == 1, "Missing or conflicting revision times")
    stamp = stamps.pop()
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    require(modified.tzinfo and modified <= now,
            "Future page revision")
    page = re.sub(r"<!--.*?-->|<(script|style)\b[^>]*>.*?</\1>", "", page, flags=re.S)
    heading = plain(TITLES[island] + " Ferry Schedule & Pricing")
    headings = [m for m in re.finditer(r"<h[23]>([^<]+)</h[23]>", page) if plain(m[1]) == heading]
    require(len(headings) == 1, "Missing or repeated schedule heading")
    panel = re.match(r"\s*<p>(.*?)</p>\s*<h[34]>(.*?)</h[34]>"
                     r"\s*<ul>(.*?)</ul>\s*<p><strong>Before You Sail:</strong></p>\s*<ul>(.*?)</ul>",
                     page[headings[0].end():], re.S)
    require(panel, "Missing schedule panel")
    prices, season, times, advice = panel.groups()
    lines, notices = items(times), items(advice)
    require(len(lines) == 3 and notices and "Schedule subject to change" in notices[-1],
            "Missing sailings or schedule warning")
    skipped = []
    row = dict(island=TITLES[island], fares=fares(prices, skipped), schedule_heading=clean(season),
               sailings=lines, notices=notices, **travel_details(page, island))
    if island == "quail":
        prefixes = ("Departs Lyttelton:", "Departs Quail Island:", "Overnight Stays")
        require("Daily Sailings" in season and all(line.startswith(prefix) for line, prefix in zip(lines, prefixes)),
                "Missing Quail departures")
        row["sailings"] = [checked for line in lines if (checked := checked_departure(line, skipped))]
        require(row["sailings"], "No usable Quail sailings")
        warning = "Keep the alternative return times together. The panel does not explain the choice."
    else:
        require("Summer Sailings" in season, "Changed Ripapa season")
        row["operating_dates"] = ripapa_dates(lines, skipped)
        answer, = re.findall(r"How long will I spend on the island\?</h3>\s*"
                             r'<div class="rank-math-answer ">\s*<p>(.*?)</p>', page, re.S)
        row["trip_faq"] = clean(answer)
        require("return" in row["trip_faq"], "Missing Ripapa return information")
        warning = ("The FAQ describes a morning trip and may give conflicting return times. "
                   "Return times for individual sailings are unconfirmed.")
        if "duration_note" in row:
            warning += " The introduction, schedule and FAQ may give different trip lengths."
        if row["operating_dates"][0] < now.astimezone(NZ).date().isoformat():
            warning += " Listed dates include past trips."
    if island == "ripapa" and row["operating_dates"][-1] < now.astimezone(NZ).date().isoformat():
        warning += " All listed dates have passed."
    if now - modified > timedelta(days=366):
        warning += " Page over 366 days old."
    meta = provenance(url, "Black Cat Cruises", latest_data=stamp)
    meta.update(currency="NZD", time_zone="Pacific/Auckland", warning=NOTE + " " + warning,
                total=1, skipped_count=len(skipped), skipped=skipped, fare_count=len(row["fares"]), paging_complete=True)
    return result_envelope([row], meta)


def lookup(argv, now=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("island", choices=PATHS, type=island_name,
                        help="Quail (Ōtamahua) or Ripapa, optionally followed by Island")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        island = parser.parse_args(argv).island
        url += PATHS[island]
        page = fetch_text(url)
        return parse(page, island, now or datetime.now(timezone.utc))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, "Black Cat Cruises"))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(url, "Black Cat Cruises"),
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify ferry panel: {exc}", provenance(url, "Black Cat Cruises"))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta, row = data["meta"], data["results"][0]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**meta))
        print("Page revised {latest_data} | {time_zone} | {fare_count} fares in NZD".format(**meta))
        print(row["island"], row["schedule_heading"])
        for fare in row["fares"]:
            print(fare["passenger"], fare["price"])
        print(*row["sailings"], *row["notices"], sep="\n")
        if "crossing_minutes" in row:
            print("Ferry crossing (minutes)", row["crossing_minutes"])
        for key in ("departure_faq", "parking_faq", "duration_note"):
            if key in row:
                print(key.replace("_", " "), "|", row[key])
        if meta["skipped"]:
            print("Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        if "trip_faq" in row:
            print("Trip FAQ |", row["trip_faq"])
        print(meta["warning"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
