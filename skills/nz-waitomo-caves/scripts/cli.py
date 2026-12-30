#!/usr/bin/env python3
"""Read advertised Discover Waitomo fares and departure details."""
import argparse
from datetime import datetime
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

OWNER = "Discover Waitomo"
BASE = "https://www.waitomo.com"
TERMS = BASE + "/terms-and-conditions"
CAVES = "/glowworms-and-caves/"
RAFT = "/black-water-rafting/legendary-black-water-rafting-co-black-"
CATEGORIES = ["Adult", "Child", "Family (2A+2C)", "Extra Child (Family Pass)"]
TOURS = {
    "glowworm": (CAVES + "waitomo-glowworm-caves", "Waitomo Glowworm Caves", CATEGORIES),
    "ruakuri": (CAVES + "ruakuri-cave", "Ruakuri Cave", CATEGORIES),
    "aranui": (CAVES + "aranui-cave", "Aranui Cave", CATEGORIES),
    "labyrinth": (RAFT + "labyrinth", "Legendary Black Water Rafting Co. Black Labyrinth",
                  ["Adult", "Youth (12-15)", "Family"]),
    "abyss": (RAFT + "abyss", "Legendary Black Water Rafting Co. Black Abyss", ["Adult"]),
}
NOTE = ("Opening hours do not confirm departures. Availability and individual eligibility unverified. "
        "Prices and times can change. Local time Pacific/Auckland. Page update unknown.")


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


def tour_name(value):
    name = plain(value)
    for code, (_, title, _) in TOURS.items():
        if name in (code, plain(title), plain(title.split("Co. ")[-1])):
            return code
    return name


def text(raw):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", raw)).split())


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.waitomo.com"}, timeout=15, max_bytes=1_000_000, expect_json=False)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect to a different page")
    page = body.decode("utf-8", "replace")
    page = re.sub(r"<!--.*?-->|<(script|style|svg|noscript)\b.*?</\1>", " ", page, flags=re.S | re.I)
    if ("</html>" not in page or "\ufffd" in page or
            re.search(r">Load more<", page, re.I) or
            re.search(r"""\srel\s*=\s*(?:next\b|["']\s*(?:[^"'\s]+\s+)*next(?=["'\s]))""", page, re.I)):
        raise ValueError("Incomplete or unexpected page")
    return page


def conditions(page, today, kind):
    content = text(page)
    first, last = single(r"Pricing Validity Price and tour times shown on our website are valid from "
                         r"(.{8,25}?) until (.{8,25}?) and are subject to change without notice", content)
    dates = [datetime.strptime(re.sub(r"(?<=\d)(st|nd|rd|th) ", " ", d), "%d %B %Y").date()
             for d in (first, last)]
    if dates[0] > today or dates[1] < dates[0]:
        raise ValueError("Outside published pricing period")
    fees = single(r"Prices include Goods and Services Tax\. We accept all major credit cards\. (A credit card fee of [\d.]+% [^.]+\.)", content)
    period = dict(valid_from=dates[0].isoformat(), valid_until=dates[1].isoformat(),
                  card_fee=fees, fare_terms=None)
    # Restrict age and family rules to the standalone tour's own rates paragraph.
    title = TOURS[kind][1].split("Co. ")[-1]
    if "Rates are in NZD" not in content and title not in content:
        return period
    paragraph = text(single(r"<strong>" + re.escape(title) +
                            r"</strong>(?:&nbsp;|\s)*</p>\s*<p>(.*?)</p>", page))
    if not paragraph.startswith(f"Rates are in NZD and are valid from {first} until {last} and are inclusive"):
        raise ValueError("Tour and general pricing periods disagree")
    if kind in ("labyrinth", "abyss"):
        rules = single(r"Minimum weight restriction (?:[^.]|\.(?=\d))+minimum age is [^.]+\.", paragraph)
        if kind == "labyrinth":
            rules += " " + single(r"Youth prices (?:[^.]|\.(?=\d))+\. Family tickets [^.]+\.", paragraph)
    else:
        rules = single(r"Child age is [^.]+\. Children under [^.]+\. Family Pass [^.]+\. "
                       r"Additional children [^.]+\.", paragraph)
    period["fare_terms"] = rules
    return period


def single(pattern, raw):
    matches = re.findall(pattern, raw, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or repeated source field")
    return matches[0]


def tour(page, kind):
    _, title, labels = TOURS[kind]
    if text(single(r"<h1\b[^>]*>(.*?)</h1>", page)) != title:
        raise ValueError("Wrong tour page")
    adult, duration = single(r"FROM LENGTH NZD\$ (\d+) (\d+ (?:minutes|hrs?)) " + re.escape(title) + " Book", text(page))
    card = single(r'>Prices</h3>\s*<hr[^>]*>\s*<ul>(.*?)</ul>', page)
    items = re.findall(r"<li>(.*?)</li>", card, re.S)
    if len(items) != len(labels) or re.sub(r"<li>.*?</li>", "", card, flags=re.S).strip():
        raise ValueError("Changed fare list")
    rows, skipped = [], []
    for pos, (label, item) in enumerate(zip(labels, items), 1):
        fare = re.fullmatch(r"NZD\$ ([1-9]\d*) (.+)", text(item))
        if not fare or plain(fare[2]) != plain(label) or re.search(r"<(?:del|s|strike)\b|line-through", item, re.I):
            skipped.append(f"row {pos} ({label} expected, found {text(item) or 'blank'})")
            continue
        if label == "Adult" and int(fare[1]) != int(adult):
            skipped.append(f"row {pos} (Adult headline and listed prices disagree)")
            continue
        rows.append(dict(category=fare[2], price_nzd=int(fare[1])))
    if not rows:
        raise ValueError(f"No readable fares. Skipped {len(skipped)}: {', '.join(skipped)}")
    info = text(single(r'class="comms1 [^>]+>(.*?)<div class="comms2 ', page))
    if kind in ("labyrinth", "abyss"):
        info = single(r"Know Before you Go (Location: .*? Opening hours: .*? Tour duration: .+?) Minimum age:", info)
    elif not info.startswith("Departure Information "):
        raise ValueError("Missing departure details")
    if not re.search(r"check[ -]in", info, re.I) or "Allow " not in info:
        raise ValueError("Missing check-in or duration")
    note = NOTE
    if skipped:
        note += f" Skipped {len(skipped)} unreadable fares: {', '.join(skipped)}."
    if kind == "ruakuri":
        note += " Use caution with duration. Navigation has shown 1.5 hrs while the tour page said allow 2 hours."
    return rows, dict(tour=title, length=duration, departure_notes=info, notice=note,
                      partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("tour", type=tour_name, choices=TOURS)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url += TOURS[args.tour][0]
        rows, fields = tour(fetch(url), args.tour)
        today = nztime.now().date()
        period = conditions(fetch(TERMS), today, args.tour)
        if period["fare_terms"] is None:
            fields["partial"] = True
            fields["notice"] += " Tour-specific fare rules unavailable. Do not infer eligibility."
        if period["valid_until"] < today.isoformat():
            fields["notice"] += " Pricing period expired. Fares and times are historical only."
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"Cannot verify tour: {exc}", None
    else:
        meta = provenance(url, OWNER, licence="Copyright " + OWNER, latest_data=period["valid_from"])
        meta.update(**period, **fields, terms_url=TERMS, currency="NZD incl GST",
                    total=len(rows), returned=len(rows), paging_complete=True)
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print("{tour} | {length} | {valid_from} to {valid_until} | {total} fares NZD incl GST".format(**meta))
            for row in rows:
                print(row["category"], row["price_nzd"])
            print(period["card_fee"])
            if period["fare_terms"]:
                print(period["fare_terms"])
            print(fields["departure_notes"], fields["notice"], TERMS, sep="\n")
            print(url, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(f"{url} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
