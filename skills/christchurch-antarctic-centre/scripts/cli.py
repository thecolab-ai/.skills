#!/usr/bin/env python3
"""Read admission prices and visitor hours at the International Antarctic Centre."""
import argparse
from datetime import datetime, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "International Antarctic Centre"
HOST = "www.iceberg.co.nz"
BASE = "https://" + HOST
GENERAL = BASE + "/general-admission/"
GUIDED = BASE + "/antarctic-guided-tours/"
TERMS = BASE + "/terms-and-conditions/"
WARNING = ("Page edits only. Price validity dates, availability and live opening status unknown. "
           "Individual activities have separate restrictions.")
MONEY = r"\$[1-9]\d*(?:\.\d{2})?"
CLOCK = r"(?:1[0-2]|[1-9])(?:[.:][0-5]\d)?[ap]m"
DETAILS = {
    "Adult": "Ages 16+",
    "Child": "Ages 5-15 | Must be booked with at least 1 adult",
    "Infant": "Ages 0-4 | Must be booked with at least 1 adult",
    "Student": "Please bring ID on the day",
    "Family": "Up to 2 adults and 2 children",
    "Additional Child": "Add an additional child to your Family Pass",
}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("Missing or repeated source field")
    return matches[0]


def verify(page, url):
    if (page.count("</html>") != 1 or (url != GENERAL and "\ufffd" in page)
            or one(r'<link rel="canonical" href="([^"]+)">', page) != url):
        raise ValueError("Unexpected or incomplete page")
    empty_page.no_next_page(page)
    stamp = one(r'property="article:modified_time" content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if not modified.tzinfo or modified > datetime.now(timezone.utc):
        raise ValueError("Undated or future page edit")
    return stamp


def general(page):
    table = one(r">General Admission Tickets</h2>(.*?)</section>", page)
    cards = re.split(r'<div class="price-item [^"]*"[^>]*>', table)[1:]
    if page.count("\ufffd") != sum(card.count("\ufffd") for card in cards):
        raise ValueError("Damaged page outside price cards")
    if len(cards) != len(DETAILS):
        raise ValueError("Changed ticket list")
    prices = {}
    seen = set()
    for card in cards:
        headings = re.findall(r"<h3\b[^>]*>([^<]*)</h3>", card)
        if not headings or (len(headings) == 1 and not headings[0].strip()):
            continue
        label = headings[0].strip()
        if len(headings) != 1 or label in seen:
            raise ValueError("Unexpected or duplicate ticket")
        seen.add(label)
        if label not in DETAILS or "\ufffd" in card:
            continue
        try:
            price = one(r'<p class="h3 full-price"[^>]*>([^<]+)</p>', card).strip()
            note = unescape(one(r'<p class="detail"[^>]*>([^<]+)</p>', card)).strip()
            if (note != DETAILS[label] or not re.fullmatch("Free" if label == "Infant" else "NZ " + MONEY, price)
                    or card.count("$") != price.count("$")):
                raise ValueError("Changed amount or conditions")
        except ValueError:
            continue
        prices[label] = dict(price_nzd=price, conditions=note)
    if "Family" not in prices:
        prices.pop("Additional Child", None)
    # List absent ticket names without guessing the identity of an unlabelled price.
    skipped = [name for name in DETAILS if name not in prices]
    adult, child = one(r"General Admission: Adult tickets are <strong>(" + MONEY +
                       r")</strong> and child tickets \(5–15 years\) are <strong>(" + MONEY +
                       r")</strong>\. Under-5s are <strong>free</strong>", page)
    for label, amount in (("Adult", adult), ("Child", child)):
        if label in prices and prices[label]["price_nzd"] != "NZ " + amount:
            raise ValueError("FAQ and price list disagree")
    if not prices:
        raise ValueError("No verifiable prices")
    hours = one(r"<p>(We are open every day, except Christmas Day: " + CLOCK + " - " + CLOCK + r"\.)</p>", page)
    duration = one(r"<p>(Allow approximately \d+(?:\.\d+)? - \d+ hours)</p>", page)
    return dict(prices=prices, regular_hours=hours, visit_duration=duration), skipped


def guided(page):
    amount = one(r'<h5 class="price [^"]+"[^>]*>(' + MONEY + r' per person, all inclusive)</h5>', page)
    duration = one(r"<p>(Allow approximately \d+ hours for the tour\.)</p>", page)
    visit = one(r"<p>We recommend allowing (\d+–\d+ hours) for your visit to enjoy the guided tour", page)
    age = one(r"<p>Please note (this experience is not suitable for children under 16 years of age)</p>", page)
    included = one(r"<p>(Your ticket includes full General Admission access,[^<]*before or after your guided tour\.)</p>", page)
    return dict(price_nzd=amount, tour_duration=duration, suggested_visit=visit, age_note=age, includes=included)


def terms(page):
    booking = one(r"<strong>BOOKINGS</strong>(.*?)<strong>CANCELLATIONS</strong>", page)
    pricing = one(r"<p>(Child pricing applies to children aged 5–15 years when accompanied by a paying adult\. "
                  r"Children under 5 years enter free of charge\. Individuals aged 16 years and over are charged "
                  r"at the adult rate\.)</p>", booking)
    supervision = one(r"<p>(Children aged 15 years and under must always be supervised by a responsible person "
                      r"aged 16 years or older\.)</p>", page)
    return dict(child_pricing=pricing, supervision=supervision)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    code, retry, url = 2, None, GENERAL
    try:
        args = parser.parse_args(argv)
        code = 6
        edits, pages = {}, {}
        for url in (GENERAL, GUIDED, TERMS):
            pages[url] = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=750000, same_page=True)
            edits[url] = verify(pages[url], url)
        url = GENERAL
        admission, skipped = general(pages[url])
        url = GUIDED
        tour = guided(pages[url])
        url = TERMS
        rules = terms(pages[url])
        url = GENERAL
        if tour["price_nzd"].split()[0] != one(r">(" + MONEY + r") per adult, all inclusive</h5>", pages[url]):
            raise ValueError("Conflicting tour prices")
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except (ValueError, OverflowError) as exc:
        message = str(exc) if code == 2 else f"Cannot verify ticket information: {exc}"
    else:
        meta = provenance(GENERAL, OWNER, latest_data=edits[GENERAL])
        meta.update(page_edits=edits, currency="NZD", timezone="Pacific/Auckland", warning=WARNING,
                    total=1, returned=1, paging_complete=True, partial=bool(skipped), skipped=skipped,
                    skipped_count=len(skipped), price_rows=len(admission["prices"]) + 1)
        for url, stamp in edits.items():
            if (datetime.now(timezone.utc) - datetime.fromisoformat(stamp.replace("Z", "+00:00"))).days > 365:
                meta["warning"] += f" Page over a year old ({url})."
        row = dict(general_admission=admission, guided_tour=tour, booking_terms=rules)
        if args.json:
            print(json.dumps(result_envelope([row], meta), ensure_ascii=False))
        else:
            print(OWNER, "(NZD, Pacific/Auckland)", "retrieved", meta["retrieved_at"])
            print(meta["warning"])
            if skipped:
                print("Partial. Skipped", len(skipped), ", ".join(skipped))
            print(GENERAL, "edited", edits[GENERAL])
            print(admission["regular_hours"], admission["visit_duration"])
            for name, price in admission["prices"].items():
                print(name, price["price_nzd"], price["conditions"], sep=" | ")
            print(GUIDED, "edited", edits[GUIDED])
            print("Antarctic Guided Tour", tour["price_nzd"], tour["age_note"], sep=" | ")
            print(tour["tour_duration"], "Suggested full visit", tour["suggested_visit"])
            print(tour["includes"])
            print(TERMS, "edited", edits[TERMS])
            print(rules["child_pricing"], rules["supervision"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(url, message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
