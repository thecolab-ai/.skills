#!/usr/bin/env python3
"""Read Auckland Sky Tower published ticket prices and seasonal hours."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import unstruck_prices, visible_html
from nztime import NZ  # noqa: E402

OWNER = "SkyCity Auckland"
URL = "https://skycityauckland.co.nz/sky-tower/"
INDEX = "https://skycityauckland.co.nz/sitemap.xml"
LICENCE = "Copyright SkyCity Auckland. All rights reserved."
WARNING = ("Price for age 2 unknown. The child bands skip age 2. Seasonal hours only. "
           "Live openings, holiday changes, availability and price effective dates unknown.")
LABELS = {
    "Ticket Prices": ["Adult (15+)", "Child (10–14)", "Child (3–9)", "Child (under 2)",
                      "Family Pack 2 adults + up to 2 children", "Sky Deck Add-on Individual / Family"],
    "Annual Pass": ["Adult Single", "Family 1 adult + 1 child", "Family 2 adults + 2 children"],
}
SEASONS = {"2-3": "February – March", "4-9": "April – September",
           "10-11": "October – November", "12-1": "December – January"}
DAYS = {"Mon–Thu": ["Mon", "Tue", "Wed", "Thu"], "Fri–Sun": ["Fri", "Sat", "Sun"]}
DAYS["Daily"] = DAYS["Mon–Thu"] + DAYS["Fri–Sun"]


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def edit_date(xml, today):
    stamp, = [e.findtext("{*}lastmod") for e in ET.fromstring(xml).findall("{*}url")
              if e.findtext("{*}loc") == URL]
    if not stamp or date.fromisoformat(stamp) > today:
        raise ValueError("Missing or future Sky Tower page edit date")
    return stamp


def plain(text):
    """Compare equivalent typography while preserving age, day and time ranges."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub(r"\s*[-‐‑‒–—―]\s*", "-", text).casefold().split())


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value)).split())


def prices(page, skipped):
    titles = re.findall(r'<h3 class="sc-pt-title">([^<]+)</h3>', page)
    tables = re.findall(r'<table class="sc-pt-table">.*?</table>', page, re.S)
    if titles != list(LABELS) or len(tables) != len(titles):
        raise ValueError("Ticket tables changed")
    result = {}
    for title, table in zip(titles, tables):
        body, = ET.fromstring(table)
        if body.tag != "tbody":
            raise ValueError("Missing ticket rows")
        if len(body) != len(LABELS[title]):
            raise ValueError("Changed ticket groups")
        rows = []
        for row, expected in zip(body, LABELS[title]):
            if row.tag != "tr" or not len(row) or row[0].tag != "th" or row[0].get("scope") != "row":
                raise ValueError("Changed ticket columns")
            label = " ".join(" ".join(row[0].itertext()).split())
            if plain(label) != plain(expected):
                raise ValueError("Changed age bands, family composition or add-on")
            amount = " ".join(" ".join(row[1].itertext()).split()) if len(row) == 2 and row[1].tag == "td" else ""
            money = r"\$[1-9]\d*(?:\.\d\d)?"
            pattern = money + " / " + money if expected.startswith("Sky Deck") else money + "|Free"
            if not re.fullmatch(pattern, amount):
                skipped.append(f"{title} / {label}")
                continue
            rows.append(dict(ticket=label, price_nzd=amount))
        if not rows:
            raise ValueError("No verifiable prices in ticket table")
        result[title] = rows
    return result


def display(t):
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", t):
        raise ValueError("Invalid Sky Tower clock")
    hour = int(t[:2])
    return str(hour % 12 or 12) + (t[2:] if t[3:] != "00" else "") + ("am" if hour < 12 else "pm")


def hours(page, skipped):
    (encoded, body), = re.findall(r"""<section [^>]*id="hours"[^>]*data-oh='([^']+)'>(.*?)</section>""", page, re.S)
    config = json.loads(html.unescape(encoded))
    if config["tz"] != "Pacific/Auckland" or config["mode"] != "last":
        raise ValueError("Unexpected hours type or zone")
    notice, = re.findall(r'<p class="sc-oh__note">([^<]+)</p>', body)
    if "weather" not in notice or "private events" not in notice:
        raise ValueError("Missing closure caveat")
    cards = re.split(r'data-season-months="([^"]+)">', body)
    if cards[1::2] != list(SEASONS):
        raise ValueError("Changed or missing seasons")
    rows = []
    checked = 0
    for key, card in zip(cards[1::2], cards[2::2]):
        season, = re.findall(r'<span class="sc-oh__season-head">([^<]+)</span>', card)
        if plain(season) != plain(SEASONS[key]):
            raise ValueError("Conflicting season name")
        lines = card.split('<div class="sc-oh__row">')[1:]
        labels = []
        checked += len(lines)
        for line in lines:
            day, = re.findall(r'<span class="sc-oh__pill">([^<]+)</span>', line)
            shown, = re.findall(r'<span class="sc-oh__hours">([^<]*)</span>', line)
            day, = [name for name in DAYS if plain(name) == plain(day)]
            labels.append(day)
            period, = [p for p in config["periods"] if p["months"] == key and p["days"] == DAYS[day]]
            try:
                start, end, last = (period[k] for k in ("open", "close", "last"))
                expected = f"{display(start)}–{display(end)} (last entry {display(last)})"
                if period["h24"] is not False or not start < last < end or plain(shown) != plain(expected):
                    raise ValueError("Printed hours and schedule disagree")
            except (KeyError, TypeError, ValueError):
                skipped.append(f"{SEASONS[key]} / {day}")
                continue
            rows.append(dict(season=SEASONS[key], days=day, opens=start, closes=end, last_entry=last))
        if labels not in (["Daily"], ["Mon–Thu", "Fri–Sun"]):
            raise ValueError("Incomplete week")
    if not rows or checked != len(config["periods"]) or checked != body.count('class="sc-oh__hours"'):
        raise ValueError("Missing or extra hours")
    return rows, clean(notice)


def admission(page):
    # Limit inclusions and concessions to the Admission Options block.
    if "Admission Options" not in page and "Pass holders enjoy" not in page:
        return {}, None
    block, = re.findall(r"<h3>Admission Options</h3>(.*?)</div>", page, re.S)
    standard, upgrade = re.findall(r"<h4>(.*?)</h4>(.*?)(?=<h4>|<p>Tickets are valid)", block, re.S)
    if ([standard[0], upgrade[0]] != ["Sky Tower Admission", "Sky Tower Admission plus Sky Deck"]
            or "Main Observation Deck" not in standard[1] or "SkyBar" not in standard[1]
            or "Sky Deck" not in upgrade[1]):
        raise ValueError("Changed admission options")
    benefits, = re.findall(r"(Pass holders enjoy [^<]+)</p>", block)
    return {title: clean(details) for title, details in (standard, upgrade)}, clean(benefits)


# rel is a space-separated list. Query separators can be HTML-escaped.
PAGING = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next\b)|(?:[?&]|&amp;)page=\d""", re.I)


def parse(page):
    page = visible_html(page, prices=True)
    unstruck_prices(page)
    if (page.count("</html>") != 1 or "\ufffd" in page or PAGING.search(page)
            or re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S) != ["Sky Tower"]):
        raise ValueError("Incomplete or unexpected Sky Tower page")
    terms, = re.findall(r"<p>(Tickets are valid for [^<]+)</p>", page)
    if (not re.match(r"Tickets are valid for [a-z1-9]+ months? from purchase\.", terms)
            or not all(s in terms for s in ("All children must be accompanied by an adult.",
                                            "SkyBar is R18+ only", "valid photo ID required"))):
        raise ValueError("Missing ticket conditions")
    options, benefits = admission(page)
    skipped = []
    slots, closure = hours(page, skipped)
    row = dict(prices=prices(page, skipped), admission_conditions=clean(terms), hours=slots,
               closure_notice=closure, admission_options=options, annual_pass_benefits=benefits)
    return row, skipped


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"skycityauckland.co.nz"}, timeout=15)
    if final.partition("#")[0].rstrip("/") != url.rstrip("/"):
        raise ValueError("Redirect changed the requested Sky Tower source")
    return body.decode("utf-8", "replace")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    url = URL
    code = 2
    retry = None
    try:
        args = parser.parse_args(argv)
        code = 6
        url = INDEX
        xml = fetch(url)
        today = datetime.now(NZ).date()
        stamp = edit_date(xml, today)
        warning = WARNING
        if (today - date.fromisoformat(stamp)).days > 365:
            warning += " Page edit over a year old. Prices and hours may be stale."
        url = URL
        page = fetch(url)
        row, skipped = parse(page)
        if not row["admission_options"]:
            warning += " Admission options and annual pass benefits unavailable."
        if skipped:
            warning += f" Rows skipped ({len(skipped)}). " + ", ".join(skipped)
        height = re.search(r"The Lookout \((\d+)m\)", row["admission_options"].get("Sky Tower Admission", ""))
        event = re.search(r"The Lookout at (\d+) metres", page)
        if height and event and height[1] != event[1]:
            warning += f" Admission lists The Lookout at {height[1]} m. The event FAQ gives {event[1]} m."
    except nzfetch.FetchError as exc:
        challenge = urlsplit(exc.refused_redirect or "").hostname == "validate.perfdrive.com"
        code = 4 if challenge or isinstance(exc, nzfetch.Blocked) else 5
        detail = "blocked by bot challenge" if challenge else str(exc)
        message, retry = f"network error: {detail}", exc.retry_after
    except (ValueError, KeyError, TypeError, ET.ParseError, RecursionError) as exc:
        message = str(exc) if code == 2 else f"Cannot verify Sky Tower data: {exc}"
    else:
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(currency="NZD", timezone="Pacific/Auckland", warning=warning, date_source=INDEX,
                    total=1, returned=1, paging_complete=True, price_rows=sum(map(len, row["prices"].values())),
                    hours_rows=len(row["hours"]), skipped_count=len(skipped), skipped=skipped)
        if args.json:
            print(json.dumps(result_envelope([row], meta), ensure_ascii=False))
        else:
            print(OWNER, URL, "Page edited", stamp, "Retrieved", meta["retrieved_at"])
            print(warning, row["admission_conditions"], sep="\n")
            for title, details in row["admission_options"].items():
                print(title, details, sep=" | ")
            if row["annual_pass_benefits"]:
                print("Annual pass", row["annual_pass_benefits"], sep=" | ")
            for title, rows in row["prices"].items():
                print(title, "(NZD)")
                for item in rows:
                    print(item["ticket"], item["price_nzd"], sep=" | ")
            print("Pacific/Auckland", row["closure_notice"])
            for line in row["hours"]:
                print(line["season"], line["days"], line["opens"], "to", line["closes"], "last entry", line["last_entry"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(url, message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
