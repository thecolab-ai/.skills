#!/usr/bin/env python3
"""Read one SkyBus route's weekly timetable in one direction."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

# HTML rel is a space-separated list of case-insensitive tokens.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next(?=[\s/>]))""", re.I)
HOST = "www.skybus.com.au"
BASE = "https://" + HOST
ROUTES = {"melbourne": "melbourne-city", "avalon": "avalon-city", "eastern": "eastern",
          "peninsula": "peninsula", "sunshine": "sunshine", "hobart": "hobart", "launceston": "launceston"}
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
NOTE = ("Weekly schedule only. Update date unknown. Check notices for holidays and stop exceptions. "
        "Notice dates may conflict. Midnight dates and actual operation unconfirmed.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=1_000_000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or parameters")
    return body.decode("utf-8", "replace")


def plain(text):
    """Normalise typography for comparison only."""
    text = re.sub("[\"'\x60\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def route_name(value):
    name = plain(value).removesuffix(" express")
    return next((route for route, slug in ROUTES.items() if plain(slug) == name), name)


def weekday(value):
    name = plain(value).title()
    return name[:3] if name in WEEKDAYS else name


def strip_hidden(block):
    return re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", block, flags=re.I | re.S)


def visible(block):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", block)).split())


def timetable(page, slug, direction, day, zone):
    title = slug.replace("-", " ").title() + " Express"
    if ("</html>" not in page or NEXT_LINK.search(page)
            or f"<h1>{title} timetable</h1>".lower() not in page.lower()):
        raise ValueError("Incomplete or unexpected route page")
    intro, = re.findall(r"</h1>(.*?)<h3>Browse timetable</h3>", page, re.S)
    extra, = re.findall(r'<!-- \.travel-planner -->(.*?)<div id="footer">', page, re.S)
    intro = strip_hidden(intro)
    notes = visible(intro)
    upcoming = re.findall(r'<a\b[^>]*href="(/' + re.escape(slug)
                          + r'-express/timetable/effective-[a-z0-9-]+/)">View timetable</a>', intro)
    tail = visible(strip_hidden(extra)).split("stop pick up & drop off details.")[-1]
    tail = re.sub(r"Q\. .*?chevron_right", "", tail).strip()
    if not notes or "\ufffd" in notes + tail:
        raise ValueError("Cannot read timetable notes")
    notice = NOTE
    valid_until = None
    if "valid until" in notes.lower():
        end, = re.findall(r"valid until (\d{1,2} [A-Za-z]+ \d{4})", notes, re.I)
        expiry = datetime.strptime(end, "%d %B %Y").date()
        if expiry < datetime.now(ZoneInfo(zone)).date():
            notice = "Published timetable has expired. Historical times only. " + NOTE
        valid_until = expiry.isoformat()
    service, = re.findall(r'id="route-plan" data-service_id="(\d+)"', page)
    menu, = re.findall(r'<select name="travel_dow"[^>]*>.*?</select>', page, re.S)
    options = re.findall(r'<option value="([^"]*)"[^>]*>([^<]*)</option>', menu)
    if ([(key, label.strip()) for key, label in options] != list(zip(DAYS, WEEKDAYS))
            or len(re.findall(r"<option\b", menu, re.I)) != len(DAYS)
            or re.search(r"""\bdata-travel_date\s*=\s*(?!\s|""|'')|\bdisabled\b""", menu, re.I)):
        raise ValueError("Expected standard Monday to Sunday timetable")
    prefix = "stop" + direction.title() + "Airport"
    matches = re.findall(prefix + r'\["([PD])"\]\.push\(\{val:"([A-Z0-9_]+)", lbl:"([^"]+)", num: "([^"]+)"', page)
    stops = {}
    roles = ""
    for role, key, label, number in matches:
        roles += role
        stops[key] = dict(name=html.unescape(label), number=number, use="pickup" if role == "P" else "dropoff")
    if (not re.fullmatch("P+D+", roles) or len(stops) != len(matches)
            or len(stops) != page.count(prefix + "[") or "\ufffd" in str(stops)):
        raise ValueError("Cannot verify stop labels and direction")
    first, last = next(iter(stops)), next(reversed(stops))
    city, airport = (first, last) if direction == "to" else (last, first)
    query = dict(service_id=service, stop_city=city, stop_airport=airport, direction=direction + "_airport",
                 day_of_week=day, travel_date="", travel_time="00:00", fetch="ALL", max="ALL", all_stops="1")
    return query, dict(route=title, direction=direction + " airport", day=day, timezone=zone, stops=stops,
                       upcoming_timetables=[BASE + path for path in upcoming],
                       notes=[x for x in (notes, tail) if x], valid_until=valid_until, latest_data=None, notice=notice)


def unique(pairs):
    values = {}
    for key, value in pairs:
        values[key] = None if key in values else value
    return values


def parse(raw, query, meta):
    feed = json.loads(raw, object_pairs_hook=unique)
    if (not isinstance(feed, dict) or set(feed) != {"ok", "data", "req", "msg", "error"}
            or feed["ok"] is not True or feed["req"] != query or feed["error"] != "" or feed["msg"] != ""
            or not isinstance(feed["data"], dict)):
        raise ValueError("Changed or unconfirmed all-stops response")
    rows, skipped = [], []
    for run, times in feed["data"].items():
        if (not re.fullmatch("[0-9]+", run) or not isinstance(times, dict) or set(times) != set(meta["stops"])
                or not all(t == "" or isinstance(t, str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", t)
                           for t in times.values())
                or {stop["use"] for k, stop in meta["stops"].items() if times[k]} != {"pickup", "dropoff"}):
            skipped.append(run or "unnamed run")
        else:
            rows.append(dict(run=run, times={k: times[k] for k in meta["stops"]}))
    if any("" in row["times"].values() for row in rows):
        meta["notice"] += " Blank stop times (—) mean no published time. Do not assume service at those stops."
    meta.update(total=len(feed["data"]), returned=len(rows), skipped=skipped, skipped_count=len(skipped),
                partial=bool(skipped), paging_complete=True)
    if not rows:
        raise ValueError("No verifiable runs")
    return result_envelope(rows, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("route", type=route_name, help="Express name or " + ", ".join(ROUTES))
    parser.add_argument("direction", type=plain, choices=("to", "from"), help="relative to the airport")
    parser.add_argument("day", type=weekday, choices=DAYS, help="Weekday name or abbreviation")
    parser.add_argument("--json", action="store_true")
    url = BASE + "/timetables/"
    try:
        args = parser.parse_args(argv)
        if args.route not in ROUTES:
            raise Invalid("Choose a route from " + ", ".join(ROUTES))
        slug = ROUTES[args.route]
        zone = "Australia/Hobart" if args.route in ("hobart", "launceston") else "Australia/Melbourne"
        url = f"{BASE}/{slug}-express/timetable/"
        query, detail = timetable(fetch(url), slug, args.direction, args.day, zone)
        feed = BASE + "/feed/timetable_ajax.php?" + urlencode(query)
        raw = fetch(feed)
        return parse(raw, query, dict(provenance(url, "SkyBus"), feed_url=feed, **detail))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, "SkyBus"))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(url, "SkyBus"), retry_after=exc.retry_after)
    except (ValueError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify SkyBus schedule ({exc})", provenance(url, "SkyBus"))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(m["route"], m["direction"], m["day"], m["timezone"], "retrieved", m["retrieved_at"], m["source_url"])
        print(m["notice"], *m["notes"], sep="\n")
        for link in m["upcoming_timetables"]:
            print("Upcoming timetable", link)
        print(m["returned"], "of", m["total"], "runs")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], "| Run IDs", *m["skipped"])
        print("Run | " + " | ".join("{name} (stop {number}, {use})".format(**s) for s in m["stops"].values()))
        for row in data["results"]:
            print(row["run"], *(t or "—" for t in row["times"].values()), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
