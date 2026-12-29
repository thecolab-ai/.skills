#!/usr/bin/env python3
"""Read Kapiti Island Nature Tours advertised starting rates and timing."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

# rel can contain several space-separated link types.
NEXT_LINK = re.compile(r"""<(?:a|link)\b[^>]*\srel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=[\s"'>])""", re.I)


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
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


OWNER = "Kapiti Island Nature Tours"
ROOT = "https://www.kapitiisland.com/"
SOURCES = {"day": "day-trips/", "guided": "guided-tours/", "overnight": "overnight-experience/"}
NOTE = ("Undated starting prices in $ as printed. Currency code, current prices and availability unknown. "
        "Times are indicative only. Sailings depend on weather and minimum numbers.")


def first_list(block):
    group = re.search(r"<ul\b[^>]*>(.*?)</ul>", block)
    return [clean(v) for v in re.findall(r"<li\b[^>]*>(.*?)</li>", group[1])] if group else []


def day(name, card):
    paragraphs = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", card)]
    (departure, hours, adult, child), = re.findall(
        r"^Departures from ((?:0?[1-9]|1[0-2])(?::[0-5]\d)?[ap]m) (\d+(?:\.\d+)?) hours on the island "
        r"From (\$\d+) per adult From (\$\d+) per child$",
        "\n".join(paragraphs), re.M)
    if not 0 < float(hours) < 24:
        raise ValueError("Invalid day trip duration")
    walks = []
    for p in paragraphs:
        track = re.match(r"^(.+? (?:Loop|Track)) [-‐‑‒–—―−] .+? (Approx .+?\.)$", p)
        if track:
            access = re.search(r"(?:Open year-round|This track is closed [^.]+)\.", p)
            walks.append(dict(name=track[1], duration=track[2], access=access[0] if access else None))
    return dict(option=name, departures_from=departure, hours_on_island=float(hours),
                from_per_adult=adult, from_per_child=child, walks=walks)


def guided(name, card):
    value = clean(card)
    if name == "Classic Day Tour":
        price, = re.findall(r"^Guided Tour 🌟 Classic Day Tour From (\$\d+) [-‐‑‒–—―−]", value)
        times, = re.findall(r"Ferry times (.+?return trip\.) ", value)
        if "Ferry departs mainland." not in times or "Cooked lunch at the Lodge." not in value:
            raise ValueError("Unrecognised Classic Day Tour")
        ride = re.search(r"The ferry ride takes (\d+ minutes)\.", value)
        walk = re.search(r"\bA (\d+(?:\.\d+)? hours?) guided walk\.", value, re.I)
        return dict(option=name, from_price=price, basis=None, ferry=times, meal="Cooked lunch at the Lodge.",
                    ferry_duration=ride[1] if ride else None, guided_walk_duration=walk[1] if walk else None)
    (pickup, dropoff, rate), = re.findall(
        r"(Wellington Pick[-‐‑‒–—―−]up Approx .+?) (Wellington Drop[-‐‑‒–—―−]off .+?) From (\$\d+) Book Wellington Return", value)
    if "Classic Day Tour" not in dropoff:
        raise ValueError("Unrecognised Wellington option")
    return dict(option=name, from_price=rate, basis=None, pickup=pickup, dropoff=dropoff)


def overnight(name, card):
    (price, minimum), = re.findall(r"Rates from (\$\d{1,3}(?:,\d{3})*\.\d\d) per couple"
                                  r"( Minimum \d+ people)? (?:Book |Limited availability\.)", clean(card))
    return dict(option=name, from_per_couple=price, minimum=minimum.removeprefix(" Minimum ") or None,
                reopening_note=None, facilities=first_list(card))


OPTIONS = {"day": ("Rangatira Experience", "Waiorua Half-Day Experience"),
           "guided": ("Classic Day Tour", "Wellington Return"),
           "overnight": ("Cabin", "Glamping Tent", "Self-Contained Cabin")}


def parse(page, section):
    page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.S)
    page = " ".join(page.split())
    if (page.count("</html>") != 1 or plain(OWNER) not in plain(clean(page))
            or NEXT_LINK.search(page) or re.search(r'[?&]page=\d', page, re.I)
            or re.search(r"under maintenance|temporarily (?:offline|unavailable)|service unavailable|unable to load",
                         clean(page), re.I)):
        raise ValueError("Unexpected or paged listing")
    start, end = page.split("Need to know")
    departure, = re.findall(r"Ferry service (Departures are from [^.]+\.)", clean(end))
    header, intro, *cards = re.split(r"<h1\b[^>]*>", start)
    names = OPTIONS[section]
    meta = provenance(ROOT + SOURCES[section], OWNER, licence="© Kapiti Island Nature Tours")
    if section == "overnight":
        group = clean(cards.pop()) if cards else ""
        if (not group.startswith("Group bookings & events") or "$" in group
                or "one nights accommodation" not in plain(clean(intro))
                or "Return ferry and all required permits" not in clean(intro)):
            raise ValueError("Check overnight options and inclusions")
        meta["inclusions"] = first_list(intro)
        extra = "One night with return ferry and required permits. Tent reopening note has no confirmed year."
    elif section == "day":
        if "Return ferry tickets DOC permit Introductory talk with a guide" not in clean(intro):
            raise ValueError("Check day trip inclusions")
        extra = "Includes return ferry, DOC permit and introductory talk."
    else:
        extra = "Guided tour prices lack a stated basis. Do not combine rates or assume a price per person."
    if len(cards) != len(names) or "$" in clean(header + intro):
        raise ValueError("Check package layout")
    rows, skipped = [], []
    headings = ("Guided Tour", "🚐 Wellington Return") if section == "guided" else names
    for name, heading, card in zip(names, headings, cards):
        if plain(clean(card.split("</h1>", 1)[0])) != plain(heading):
            raise ValueError("Check package headings")
        try:
            if clean(card).count("$") != (2 if section == "day" else 1):
                raise ValueError("Unexpected price count")
            row = {"day": day, "guided": guided, "overnight": overnight}[section](name, card)
            if name == "Glamping Tent":
                row["reopening_note"], = re.findall(r"Glamping Tent \(([^)]+)\)", clean(intro))
            rows.append(row)
        except ValueError:
            skipped.append(name)
    if not rows:
        raise ValueError("No verifiable packages")
    if skipped:
        extra += f" Skipped {len(skipped)} unverifiable options: " + ", ".join(skipped)
    meta.update(latest_data=None, total=len(names), returned=len(rows), paging_complete=True,
                skipped=skipped, skipped_count=len(skipped), partial=bool(skipped),
                warning=NOTE + " " + extra, timezone="Pacific/Auckland", departure=departure, currency=None)
    return result_envelope(rows, meta)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.kapitiisland.com"}, timeout=12, max_bytes=450000)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested resource")
    return body.decode("utf-8", "replace")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", type=plain, choices=SOURCES)
    parser.add_argument("--json", action="store_true")
    url, owner = ROOT + SOURCES["day"], OWNER
    try:
        args = parser.parse_args(argv)
        url = ROOT + SOURCES[args.section]
        page = fetch_text(url)
        data = parse(page, args.section)
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify island prices: {exc}"
        if code == 4:
            message += ". The site can refuse cloud servers. Try a home connection."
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
        print(meta["departure"], "Pacific/Auckland |", meta["warning"])
        print(meta["returned"], "of", meta["total"])
        if meta.get("inclusions"):
            print("Includes", ", ".join(meta["inclusions"]))
        for row in data["results"]:
            print(" | ".join(f"{key.replace('_', ' ')} {value if value is not None else 'unknown'}"
                             for key, value in row.items() if not isinstance(value, list)))
            if row.get("facilities"):
                print("  Facilities", ", ".join(row["facilities"]))
            for walk in row.get("walks", []):
                print(" ", walk["name"], walk["duration"], walk["access"] or "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
