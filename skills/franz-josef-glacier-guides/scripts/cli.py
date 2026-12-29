#!/usr/bin/env python3
"""Read one Franz Josef Glacier Guides day trip's fare and operating details."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ  # noqa: E402
import nzfetch  # noqa: E402

# HTML rel is a space-separated list of link types.
PAGING_LINK = re.compile(
    r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=[\s"'])|next(?=[\s>]))"""
    r"""|\shref\s*=\s*["']?[^"'<>\s]*(?:\?page=|&(?:amp;)?page=|/page/)\d""", re.I,
)

OWNER = "Franz Josef Glacier Guides"
HOST = "www.franzjosefglacier.com"
BASE = "https://www.franzjosefglacier.com/choose-your-experience/"
TERMS = "https://www.franzjosefglacier.com/terms-and-conditions/"
LICENCE = "Copyright Ngāi Tahu Tourism. No open licence identified."
TOURS = {
    "landing": ("glacier-encounter", "Glacier Landing"),
    "hike": ("glacier-heli-hike", "Glacier Heli Hike"),
    "adventure": ("glacier-adventure", "Franz Josef Glacier Adventure"),
    "climb": ("glacier-heli-ice-climb", "Glacier Heli Ice Climb"),
}
WARNING = ("Published timetable only. Times assumed local to Franz Josef (Pacific/Auckland). "
           "Weather and group requirements can affect departures. No live availability. "
           "Duration includes check-in. Actual time on ice and suitability unknown. "
           "Additional restrictions apply. No eligibility assessment.")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def tour_name(value):
    name = plain(value)
    aliases = {"encounter": "landing", "heli hike": "hike", "heli ice climb": "climb",
               "ice climb": "climb"}
    for key, (slug, title) in TOURS.items():
        aliases[plain(slug)] = aliases[plain(title)] = key
    return aliases.get(name, name)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def single(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or repeated trip details")
    return matches[0]


def verify(page, url):
    if (page.count("</html>") != 1 or "\ufffd" in page or PAGING_LINK.search(page)
            or f'<link rel="canonical" href="{url}"' not in page):
        raise ValueError("Unexpected or incomplete page")
    page = re.sub(r"<(script|style)\b[^>]*>.*?</\1>|<!--.*?-->", "", page, flags=re.S)
    if re.search(r"service (?:temporarily )?unavailable|under maintenance", clean(page), re.I):
        raise ValueError("Source unavailable")
    return page


def fare(page, age, today):
    if page.count("<table") != 1 or not re.search(r'<h3>Pricing:</h3>\s*<table class="half">', page):
        raise ValueError("Changed pricing section")
    table = ET.fromstring(single(r"<table\b.*?</table>", page))
    prices, conditions = table
    if ([e.tag for e in table] != ["tr", "tr"] or [c.tag for c in prices] != ["td", "td"]
            or [c.tag for c in conditions] != ["th"] or conditions[0].get("colspan") != "2"):
        raise ValueError("Changed fare columns")
    label, price = [" ".join(" ".join(c.itertext()).split()) for c in prices]
    note = " ".join(" ".join(conditions[0].itertext()).split())
    if label != "Adult or Child" or not re.fullmatch(r"\$[1-9]\d{0,2}(?:,\d{3})*", price):
        raise ValueError("Changed fare or ticket type")
    date_text = single(r"(?i)\bvalid until (\d{1,2} [A-Za-z]+ \d{4})\.?$", note)
    until = datetime.strptime(date_text, "%d %B %Y").date()
    if age not in note and not note.startswith("Valid until "):
        raise ValueError("Unexpected age or price condition")
    return dict(ticket=label, price_nzd=int(price[1:].replace(",", "")), valid_until=until.isoformat(),
                price_conditions=note)


def parse_trip(raw, tour, today):
    slug, title = TOURS[tour]
    page = verify(raw, BASE + slug + "/")
    if clean(single(r"<h1>(.*?)</h1>", page)) != title:
        raise ValueError("Wrong trip")
    pairs = re.findall(r'<h4 class="itinerary-subtitle">([^<]+)</h4>\s*'
                       r'<p class="itinerary-text">(.*?)</p>', page, re.S)
    info = {k: clean(v) for k, v in pairs}
    if len(info) != len(pairs) or len(pairs) != page.count('class="itinerary-subtitle"'):
        raise ValueError("Changed itinerary fields")
    duration, age, ratio = (info[key] for key in ("Tour Duration", "Minimum Age", "Guide to Guest Ratio"))
    if (not re.fullmatch(r"(?:Up to )?[1-9]\d* hours? from time of check-in to the end of the trip", duration)
            or not re.fullmatch(r"[1-9]\d* years", age)
            or not re.fullmatch(r"1 guide (?:to|with) [1-9]\d* guests(?: per booking\.)?", ratio)):
        raise ValueError("Unrecognised itinerary values")
    times_label, = [k for k in info if k.startswith("Tour Times")]
    times = info[times_label]
    if times_label not in ("Tour Times", "Tour Times (Summer)") or not times:
        raise ValueError("Changed tour times")
    answers = [clean(body) for body in re.findall(r'<div class="faq__a">(.*?)</div>', page, re.S)]
    check, = [body for body in answers if "Check-in time:" in body]
    if not re.match(r"Address(?: for check in)?: Glacier Base, .+, Franz Josef, \d{4}, New Zealand\.? "
                    r"Check-in time: .+ It is important that you arrive", check):
        raise ValueError("Incomplete check-in details")
    if tour in ("landing", "hike"):
        lead = single(r"Check-in time: (\d+) minutes prior to trip departure", check)
        if times_label != "Tour Times (Summer)":
            raise ValueError("Missing summer label")
        if tour == "hike":
            slots = re.findall(r"Check in (\d+:\d\d[ap]m) for (\d+:\d\d[ap]m) trip", check)
            advertised = re.findall(r"\d+:\d\d[ap]m", times)
            if (not slots or advertised != [departure for _, departure in slots]
                    or f"check in {lead} min prior" not in times):
                raise ValueError("Conflicting hike departures or check-in notice")
            for arrival, departure in slots:
                start, end = [datetime.strptime(t, "%I:%M%p") for t in (arrival, departure)]
                if (end-start).total_seconds() != 60 * int(lead):
                    raise ValueError("Conflicting check-in times")
        elif times != "Daily departures":
            raise ValueError("Changed landing schedule")
    else:
        clock = single(r"Check-in time: (\d+\.\d\d[ap]m)", check)
        departure = single(r"\b(\d+:\d\d[ap]m) (?:departure|\()", times)
        if (clock not in times.replace(":", ".") or
                datetime.strptime(clock, "%I.%M%p") >= datetime.strptime(departure, "%I:%M%p")):
            raise ValueError("Cannot verify departure or check-in")
        if tour == "climb" and ("year round on demand" not in times or f"{departure} briefing" not in check):
            raise ValueError("Missing on-demand or briefing qualification")
        if tour == "adventure" and not re.search(r"Daily departures at .+ \([A-Za-z]+ - [A-Za-z]+\)", times):
            raise ValueError("Missing adventure season")
    paragraphs = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", page, re.S)]
    groups = [p for p in paragraphs if re.search(r"minimum of \d+ guests|minimum and maximum occupancy|"
                                                 r"maximum and minimum requirement", p)]
    ice_time = info.get("Ice Time") or None
    faq_ice_time = None
    warning = WARNING
    if ice_time and tour in ("hike", "adventure"):
        # The FAQ gives a different number from the itinerary on both trips.
        # Never present just one of these estimates if the other disappears.
        # Match a complete estimate inside one answer, never part of a range.
        candidates = [a for a in answers if "on the ice for" in a]
        estimate = None
        if len(candidates) == 1 and candidates[0].count("on the ice for") == 1:
            estimate = re.search(r"on the ice for ((?:up to )?(?:\d+(?:\.\d+)?|two and a half) "
                                 r"(?:hours?|minutes?))(?=[,.]|$)", candidates[0])
        if estimate:
            faq_ice_time = estimate[1]
            warning += " Ice time estimates may differ between the itinerary and FAQ. Neither is guaranteed."
        else:
            ice_time = None
            warning += " Could not verify both ice time estimates."
    if tour != "landing":
        if not any("minimum of" in p and "hours in advance" in p for p in groups):
            raise ValueError("Missing minimum group or reconfirmation terms")
        if tour in ("adventure", "climb") and not any("maximum" in p and "guests" in p for p in groups):
            raise ValueError("Missing group size restrictions")
        restriction = single(r"Are over the age of \d+ years old", clean(page))
        warning += f" Itinerary minimum age is {age}. Restrictions say “{restriction}”. Exact boundary unknown."
    if tour == "climb":
        warning += " The itinerary calls the time a departure and the check-in section calls it a briefing."
    ticket = fare(page, age, today)
    if ticket["valid_until"] < today.isoformat():
        warning = "Expired fare. Current price unknown. " + warning
    return dict(tour=title, **ticket, duration=duration, times_label=times_label, times=times,
                itinerary_ice_time=ice_time, faq_ice_time=faq_ice_time, food=info.get("Food") or None,
                check_in=check, guide_ratio=ratio, minimum_age_label=age, group_conditions=groups, warning=warning)


def terms(raw):
    text = clean(verify(raw, TERMS))
    return dict(currency_statement=single(r"All prices are in New Zealand Dollars \(NZD\) and include GST where applicable\.", text),
                accompanied=single(r"Guests under \d+ must be accompanied by a paying parent or guardian [^.]+\.", text))


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("tour", type=tour_name, choices=TOURS, help="tour code or quoted tour name")
    parser.add_argument("--json", action="store_true")
    url = BASE
    retry = None
    try:
        args = parser.parse_args(argv)
    except ValueError as exc:
        code, message = 2, str(exc)
    else:
        try:
            trip_url = url = BASE + TOURS[args.tour][0] + "/"
            page = fetch_text(url, allowed_hosts={HOST}, timeout=15)
            row = parse_trip(page, args.tour, datetime.now(NZ).date())
            url = TERMS
            row.update(terms(fetch_text(url, allowed_hosts={HOST}, timeout=15)))
        except nzfetch.FetchError as exc:
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message, retry = f"network error: {exc}", exc.retry_after
        except (ValueError, KeyError, ET.ParseError) as exc:
            code, message = 6, f"Could not verify trip: {exc}"
        else:
            meta = provenance(trip_url, OWNER, licence=LICENCE, latest_data=row["valid_until"])
            meta.update(terms_url=TERMS, total=1, returned=1, paging_complete=True, date_basis="fare valid until")
            if args.json:
                print(json.dumps(result_envelope([row], meta), ensure_ascii=False))
            else:
                print(OWNER, trip_url, TERMS, "Retrieved", meta["retrieved_at"])
                print(row["tour"], row["ticket"], "NZD", row["price_nzd"], row["price_conditions"])
                print(row["currency_statement"], row["accompanied"])
                print(row["times_label"], row["times"])
                print(row["check_in"])
                print(row["duration"], row["guide_ratio"], "Minimum age listed", row["minimum_age_label"], sep=" | ")
                if row["itinerary_ice_time"]:
                    print("Ice time (itinerary)", row["itinerary_ice_time"])
                if row["faq_ice_time"]:
                    print("Ice time (FAQ)", row["faq_ice_time"])
                if row["food"]:
                    print("Food", row["food"])
                print(*row["group_conditions"], row["warning"], sep="\n")
            return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(url, message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
