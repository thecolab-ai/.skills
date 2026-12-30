#!/usr/bin/env python3
"""Read Marlborough bus route fares and council travel conditions."""
import argparse
import html
import json
import math
from pathlib import Path
import re
import sys
import time
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(s):
    if re.search(r"<(?:del|s|strike|template)\b|<[^>]+(?:\shidden\b|line-through|display\s*:\s*none"
                 r"""|visibility\s*:\s*hidden|aria-hidden\s*=\s*['"]?true)""", s, re.I):
        raise ValueError("Hidden or withdrawn fare information")
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


OWNER = "Marlborough District Council"
HOST = "www.marlborough.govt.nz"
BASE = "https://" + HOST + "/services/bus-services/"
INDEX = BASE + "bus-routes-in-marlborough/"
GENERAL = BASE + "about-our-bus-services"
ROUTES = {
    "1": ("Springlands-Riversdale (North Route)", "bus-route-1-springlands-riversdale-north-route"),
    "2": ("Redwoodtown-Witherlea (South Route)", "bus-route-2-redwoodtown-witherlea-south-route"),
    "3": ("Picton-Blenheim", "bus-route-3-blenheim-picton"),
}
LICENCE = "© Marlborough District Council. Personal non-commercial use. See council terms."
MONEY = r"\$(\d+\.\d{2})"


def amount(digits):
    value = float(digits)
    if not math.isfinite(value):
        raise ValueError("Invalid fare amount")
    return value


def route_number(value):
    term = plain(value)
    if re.search(r"(?<!\w)[-\u2010-\u2015\u2212]\s*\d", unicodedata.normalize("NFKC", html.unescape(value))):
        raise InputError("Choose a positive route number")
    for number, (name, _) in ROUTES.items():
        if term in (number, "route " + number, plain(name), plain(name.split(" (")[0]),
                    plain(f"Bus Route {number}: {name}")):
            return number
    aliases = {
        "1": ("north", "north route", "blenheim north", "springlands", "riversdale"),
        "2": ("south", "south route", "blenheim south", "redwoodtown", "witherlea"),
        "3": ("picton", "spring creek", "blenheim picton", "picton blenheim via spring creek"),
    }
    for number, names in aliases.items():
        if term in names:
            return number
    raise InputError("Choose 1 (North), 2 (South) or 3 (Picton via Spring Creek)")


def body(page, title):
    page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.S)
    page = " ".join(page.split())
    if (page.count("</html>") != 1 or re.findall("<h1>(.*?)</h1>", page) != [title]
            or re.search(r"""\brel\s*=\s*['"]?next\b|[?&]page=\d""", page, re.I)):
        raise ValueError("Unexpected or incomplete bus page")
    return page.split("<h1>")[1]


def route3(fares, skipped):
    header = "Child (5 - 18 years)/ Tertiary Student/Concession Card Holders"
    clean(fares.partition("<thead>")[0])
    if re.search(r"<t[dh]\b[^>]*\s(?:row|col)span\s*=", fares, re.I):
        raise ValueError("Merged Picton fare columns or rows")
    (head, table, after), = re.findall(r"<thead>(.*?)</thead><tbody>(.*?)</tbody></table>(.*)", fares)
    journeys = {
        "Blenheim to Picton / Picton to Blenheim", "Blenheim to Spring Creek / Spring Creek to Blenheim",
        "Picton to Spring Creek / Spring Creek to Picton",
    }
    lines = re.findall(r"<tr\b[^>]*>.*?</tr>", table)
    if (clean(head) != "Route Adult " + header or len(lines) != len(journeys)
            or re.sub(r"<tr\b[^>]*>.*?</tr>", "", table).strip()):
        raise ValueError("Changed Picton fare table")
    rows = []
    seen = set()
    for pos, line in enumerate(lines, 1):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", line)
        pair = f"Picton fare row {pos}"
        try:
            if cells:
                pair = clean(cells[0]) or pair
        except ValueError:
            skipped.append(pair)
            continue
        if pair in journeys:
            if pair in seen:
                raise ValueError("Repeated Picton journey")
            seen.add(pair)
        try:
            clean(line)  # Check for hidden or withdrawn cells, including their wrappers.
            if pair not in journeys or len(cells) != 3:
                raise ValueError("Unknown journey or columns")
            adult, reduced = map(clean, cells[1:])
            if not re.fullmatch(MONEY, adult) or not re.fullmatch(MONEY, reduced):
                raise ValueError("Unknown fare")
            adult, reduced = amount(adult[1:]), amount(reduced[1:])
        except ValueError:
            skipped.append(pair)
            continue
        rows.append(dict(journey=pair, adult_nzd=adult, concession_nzd=reduced,
                         concession_label=header))
    if not rows:
        raise ValueError("No verifiable Picton fares")
    terms, hours = clean(after).split(" Operating hours ")
    if "operates" not in hours or "Hail and Ride Service in Picton" not in hours:
        raise ValueError("Check Picton operating conditions")
    return rows, terms, hours


def parse(page, number, general):
    name, path = ROUTES[number]
    content = body(page, f"Bus Route {number}: {name}")
    before, rest = content.split("<h2>Fares</h2>")
    fares, _ = rest.split("How to use Marlborough")
    if "Bring cash - this is a cash only bus service." not in clean(before):
        raise ValueError("Changed payment terms")
    skipped = []
    if number == "3":
        rows, terms, hours = route3(fares, skipped)
    else:
        label = "Children and concession card holders"
        (adult, reduced, terms), = re.findall("^Adults " + MONEY + " " + label + " " + MONEY + r"\. (.+)$",
                                             clean(fares))
        rows = [dict(journey=name, adult_nzd=amount(adult), concession_nzd=amount(reduced),
                     concession_label=label)]
        hours = None
    if "$" in terms or "provide ID" not in terms or "SuperGold" not in terms or "free" not in terms:
        raise ValueError("Changed fare conditions")
    about = clean(body(general, "About Our Bus Services"))
    rules, = re.findall(r" Fares (.+?) Bikes on buses ", about)
    if "Public Holidays" not in rules or "SuperGold" not in rules or "cash only service" not in about:
        raise ValueError("General conditions missing or inconsistent")
    bike_rules = re.findall(r" Bikes on buses .*? Bike rack rules (.+?) Using the bike rack\b", about)
    meta = provenance(INDEX + path, OWNER, licence=LICENCE)
    meta.update(latest_data=None, timezone="Pacific/Auckland", total=len(rows) + len(skipped), returned=len(rows),
                partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                bike_rack_rules=bike_rules[0] if len(bike_rules) == 1 else None,
                paging_complete=True, route=number, name=name, route_conditions=terms,
                operating_notes=hours, general_conditions=rules, conditions_url=GENERAL,
                warning="Undated listed cash fares in NZD. Current prices and actual services unknown.")
    if skipped:
        meta["warning"] += f" Skipped {len(skipped)} unverifiable journeys. Their fares are unknown."
    return result_envelope(rows, meta)


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=12, max_bytes=450000,
        expect_json=False)
    expected, target = urlsplit(url), urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower().removesuffix(":443") != expected.netloc
            or target.path.removesuffix("/") != expected.path.removesuffix("/") or target.query):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("route", type=route_number, help="1 (North), 2 (South), 3 (Picton) or route name")
    parser.add_argument("--json", action="store_true")
    url, owner = INDEX, OWNER
    try:
        args = parser.parse_args(argv)
        url = INDEX + ROUTES[args.route][1]
        page = fetch(url)
        body(page, f"Bus Route {args.route}: {ROUTES[args.route][0]}")
        time.sleep(7)  # Council crawl delay between the two pages.
        data = parse(page, args.route, fetch(GENERAL))
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify bus fares: {exc}"
        if code == 4:
            message += ". The council can refuse cloud servers. Try a home connection."
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(url, owner),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(meta["licence"], url, "retrieved", meta["retrieved_at"])
        print("Date unknown", "Pacific/Auckland |", meta["warning"])
        print(meta["returned"], "of", meta["total"])
        print(meta["route"], meta["name"], "Cash only", meta["route_conditions"])
        print(meta["conditions_url"], meta["general_conditions"])
        for item in meta["skipped"]:
            print("Skipped", item)
        if meta["bike_rack_rules"]:
            print("Bike rack rules", meta["bike_rack_rules"])
        print("Operating notes", meta["operating_notes"] or "unknown")
        for row in data["results"]:
            print(row["journey"], "Adult", row["adult_nzd"], row["concession_label"], row["concession_nzd"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
