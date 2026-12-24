#!/usr/bin/env python3
"""Read one public Selwyn Community Education upcoming course page."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.selwyncomed.school.nz"
BASE = f"https://{HOST}/upcoming-courses/"
OWNER = "Selwyn Community Education"
SLUG = r"[0-9]+-[a-z0-9-]+"
NOTICE = ("Page update unknown. Listings may change. Local start and final end only. "
          "If the schedule and event times disagree, the time is uncertain. "
          "Advertised NZD fees may be subsidised. Eligibility, extra costs, vacancies and cancellations "
          "unknown. Check the course link for details.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def only(pattern, source):
    item, = re.findall(pattern, source, re.S)
    return item


def categories(page):
    if "</html>" not in page:
        raise ValueError("Incomplete course page")
    menu = only(r'<select [^>]*id="arlo-filter-category"[^>]*>(.*?)</select>', page)
    options = re.findall(r'<option value="([^"]*)"([^>]*)>(.*?)</option>', menu)
    if len(options) != menu.count("<option") or len(options) < 2 or options[0][0]:
        raise ValueError("Incomplete category list")
    result = {}
    selected = []
    for key, attrs, label in options[1:]:
        if not re.fullmatch(SLUG, key) or key in result or not clean(label):
            raise ValueError("Unexpected category")
        result[key] = clean(label)
        if "selected" in attrs:
            selected.append(key)
    return result, selected


def pagination(page, number, category):
    bar = only(r'<div class="arlo-pagination">(.*?)</div>', page).strip()
    if not bar:
        if number != 1:
            raise Invalid("No such course page")
        return 1
    current = int(only(r'aria-current="page" class="page-numbers current">(\d+)</span>', bar))
    if current != number:
        raise Invalid("Source returned a different page")
    # Account for every anchor before trusting the highest page number.
    anchor = r"""<a class=(["'])(?:(prev|next) )?page-numbers\1 href=(["'])([^"']+)\3>([^<]+)</a>"""
    links = re.findall(anchor, bar)
    if len(links) != len(re.findall(r"<a\b", bar, re.I)):
        raise ValueError("Unrecognised course paging link")
    numbers, next_links = [], []
    for _, direction, _, url, label in links:
        if direction == "next":
            next_links.append(url)
        elif direction == "prev":
            if number == 1 or url != page_url(number - 1, category, explicit=True):
                raise ValueError("Unexpected previous page")
        elif label.isdecimal() and url == page_url(int(label), category, explicit=True):
            numbers.append(int(label))
        else:
            raise ValueError("Changed course paging links")
    dangling_dots = r"""class="page-numbers dots">[^<]*</span>\s*(?:$|<a class=["']next )"""
    if not numbers or re.search(dangling_dots, bar):
        raise ValueError("No verifiable page count")
    last = max(current, *numbers)
    expected = [page_url(number + 1, category)] if number < last else []
    if next_links != expected:
        raise ValueError("Missing or unexpected next page")
    return last


def page_url(number, category, explicit=False):
    path = f"page/{number}/" if number > 1 or explicit else ""
    return BASE + path + (f"?arlo-category={category}" if category else "")


def local(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None or stamp.utcoffset() != stamp.astimezone(NZ).utcoffset():
        raise ValueError("Unverified NZ offset")
    return stamp


def course_title(card, event):
    url, name = only(r'<h4 class="arlo-name"><a href="([^"]+)">(.*?)</a></h4>', card)
    if (not url.startswith(f"https://{HOST}/courses/") or event["url"] != url
            or not clean(name) or clean(name) != clean(event["name"])):
        raise ValueError("Course card and event disagree")
    return clean(name)


def advertised_fee(card, event):
    prices = re.findall(r'class="arlo-offers">(.*?)</div>', card, re.S)
    offer = event.get("offers")
    if len(prices) != 1 or not isinstance(offer, dict):
        return None
    fee = clean(prices[0])
    if (offer.get("priceCurrency") == "NZD" and offer.get("lowPrice") == offer.get("highPrice")
            and re.fullmatch(r"\$[\d,]+\.\d{2} incl\. GST", fee)
            and fee.split()[0][1:].replace(",", "") == offer.get("lowPrice")):
        return fee
    return None


def course(card, event, title):
    start = local(event["startDate"])
    end = local(event["endDate"])
    day = clean(only(r'class="arlo-date">(.*?)</div>', card))
    if event["eventStatus"] != "https://schema.org/EventScheduled":
        raise ValueError("Check event status with Selwyn")
    if end < start or day != start.strftime("%A %d %B"):
        raise ValueError("Course dates disagree")
    schedule = clean(only(r'class="arlo-event-session-description">(.*?)</span>', card))
    venue = clean(only(r'class="arlo-event-location">(.*?)</span>', card))
    if not venue or not schedule:
        raise ValueError("Missing course detail")
    return dict(title=title, url=event["url"], start=start.isoformat(), end=end.isoformat(), schedule=schedule,
                venue=venue, advertised_fee=advertised_fee(card, event), ended=end < datetime.now(NZ))


def parse(page, number, category):
    listing = only('<ul class="arlo-list upcoming">(.*?)</ul>', page)
    if listing.strip() == '<p class="arlo-no-results">No events to show</p>':
        if number > 1:
            raise Invalid("No such course page")
        if pagination(page, number, category) != 1:
            raise ValueError("Empty course list has more pages")
        return [], 1, []
    last = pagination(page, number, category)
    cards = re.findall('<li class="arlo-cf">(.*?)</li>', listing, re.S)
    structures = [json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>',
                                                     listing, re.S)]
    events = [item for item in structures if item["@type"] == "Event"]
    index, = [item["itemListElement"] for item in structures if item["@type"] == "ItemList"]
    if (not cards or len(cards) != listing.count('class="arlo-name"') or len(cards) != len(events)
            or [item["position"] for item in index] != list(range(1, len(cards) + 1))
            or len(cards) > 50 or (number < last and len(cards) != 50)):
        raise ValueError("Incomplete course listings")
    rows, skipped = [], []
    for card, event in zip(cards, events):
        # A mismatched pair makes the ordering of the whole page suspect.
        title = course_title(card, event)
        try:
            rows.append(course(card, event, title))
        except (ValueError, KeyError, TypeError, OverflowError):
            skipped.append(title)
    if not rows:
        raise ValueError("No verifiable course details")
    return rows, last, skipped


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--categories", action="store_true")
    parser.add_argument("--category", help="exact category code from --categories")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        if args.page < 1 or (args.category is not None and not re.fullmatch(SLUG, args.category)):
            raise Invalid("Use positive pages and published category codes")
        if args.categories and (args.page != 1 or args.category):
            raise Invalid("List categories separately")
        url = page_url(args.page, args.category)
        page = nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=1500000)
        menu, selected = categories(page)
        if selected != ([args.category] if args.category else []):
            raise Invalid("Unknown or ignored category. See --categories.")
        if args.categories:
            rows = [dict(code=key, label=label) for key, label in menu.items()]
            latest, last, skipped = None, 1, []
        else:
            rows, last, skipped = parse(page, args.page, args.category)
            latest = max((row["start"] for row in rows), default=None)
        meta = provenance(url, OWNER, latest_data=latest, licence="No open licence identified")
        total = len(rows) + len(skipped) if last == 1 else None
        notice = NOTICE if rows else "No events to show"
        if skipped:
            notice = f"Partial page. Skipped {len(skipped)} unverifiable listings ({', '.join(skipped)}). " + notice
        meta.update(page=args.page, pages=last, total=total, returned=len(rows), paging_complete=last == 1,
                    next_page=args.page + 1 if args.page < last else None, category=args.category,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    timezone="Pacific/Auckland", notice=notice, currency="NZD")
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify courses or page ({exc}). Check Selwyn.", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "page", meta["page"], "of", meta["pages"], "returned", meta["returned"],
              "total", meta["total"] if meta["total"] is not None else "unknown")
        print(meta["notice"])
        for row in data["results"]:
            if "code" in row:
                print(row["code"], row["label"])
            else:
                print(row["title"], "(past)" if row["ended"] else "", row["start"], "to", row["end"],
                      row["schedule"], row["venue"], row["advertised_fee"] or "fee unknown", row["url"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
