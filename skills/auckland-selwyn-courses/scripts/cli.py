#!/usr/bin/env python3
"""Read one public Selwyn Community Education upcoming course page."""
import argparse
from datetime import datetime
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

# The rel attribute can contain several space-separated tokens in any order.
NEXT_REL = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])"""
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


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def only(pattern, source):
    item, = re.findall(pattern, source, re.S)
    return item


def categories(page, skipped=None):
    if "</html>" not in page:
        raise ValueError("Incomplete course page")
    menu = only(r'<select [^>]*id="arlo-filter-category"[^>]*>(.*?)</select>', page)
    options = re.findall(r'<option value="([^"]*)"([^>]*)>(.*?)</option>', menu)
    if len(options) != menu.count("<option") or len(options) < 2 or options[0][0]:
        raise ValueError("Incomplete category list")
    result = {}
    selected = []
    for pos, (key, attrs, label) in enumerate(options[1:], 1):
        if "selected" in attrs:
            selected.append(key)
        if not re.fullmatch(SLUG, key) or key in result or not clean(label):
            if skipped is None:
                raise ValueError("Unexpected category")
            skipped.append(clean(label) or f"Category {pos}")
            continue
        result[key] = clean(label)
    if not result:
        raise ValueError("No verifiable categories")
    return result, selected


def pagination(page, number, category):
    bar = only(r'<div class="arlo-pagination">(.*?)</div>', page).strip()
    if not bar:
        if re.search(NEXT_REL, page, re.I):
            raise ValueError("Next page without course navigation")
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


def fees(card, event):
    """Keep the printed GST wording separate from the structured offer range."""
    prices = re.findall(r'<div\b[^>]*\sclass="arlo-offers"[^>]*>.*?</div>', card, re.S)
    offer = event.get("offers")
    if (len(prices) != 1 or not isinstance(offer, dict) or offer.get("priceCurrency") != "NZD"
            or re.search(r"<(?:s|strike|del)\b|line-through|\bhidden\b|display\s*:\s*none", prices[0], re.I)):
        return None, None
    fee = clean(prices[0])
    low, high = offer.get("lowPrice"), offer.get("highPrice")
    if (not re.fullmatch(r"\$(?:\d+|\d{1,3}(?:,\d{3})+)\.\d{2} incl\. GST", fee)
            or fee.split()[0][1:].replace(",", "") != low or offer.get("price", low) != low
            or not isinstance(high, str) or not re.fullmatch(r"\d+\.\d{2}", high)
            or Decimal(high) < Decimal(low)):
        return None, None
    return fee, (dict(low=low, high=high) if low != high else None)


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
    fee, price_range = fees(card, event)
    return dict(title=title, url=event["url"], start=start.isoformat(), end=end.isoformat(), schedule=schedule,
                venue=venue, advertised_fee=fee, offer_range_nzd=price_range, ended=end < datetime.now(NZ))


def parse(page, number, category):
    page = visible_html(page, keep_scripts=True, prices=True)
    listing = only('<ul class="arlo-list upcoming">(.*?)</ul>', page)
    if listing.strip() == '<p class="arlo-no-results">No events to show</p>':
        if number > 1:
            raise Invalid("No such course page")
        if (pagination(page, number, category) != 1 or re.search(
                r"""class="arlo-name"|class="arlo-cf"|service unavailable|maintenance|unable to load""",
                page, re.I)):
            raise ValueError("Conflicting empty course listing")
        return [], 1, []
    last = pagination(page, number, category)
    # Each card is followed by its own Event and optionally a Course.
    # Pair locally so a missing or invalid Event cannot shift later sessions.
    cards = listing.split('<li class="arlo-cf">')[1:]
    script = r'<script type="application/ld\+json">(.*?)</script>'
    structures = [re.findall(script, block, re.S) for block in cards]
    if not cards or not structures[-1]:
        raise ValueError("Missing course index")
    summary = json.loads(structures[-1].pop())
    index = summary["itemListElement"]
    if (summary["@type"] != "ItemList" or listing.count('class="arlo-name"') > len(cards)
            or [item["position"] for item in index] != list(range(1, len(cards) + 1))
            or len(cards) > 50 or (number < last and len(cards) != 50)):
        raise ValueError("Incomplete course listings")
    rows, skipped = [], []
    for pos, (block, records) in enumerate(zip(cards, structures), 1):
        card, closing, _ = block.partition("</li>")
        heading = re.search(r"<h4\b[^>]*>(.*?)</h4>", card, re.S)
        title = (clean(heading[1]) if heading else "") or f"Listing {pos}"
        try:
            if not closing or len(records) not in (1, 2):
                raise ValueError("Missing event")
            items = [json.loads(record) for record in records]
            event, = [item for item in items if item["@type"] == "Event"]
            if any(item["@type"] not in ("Event", "Course") for item in items):
                raise ValueError("Unexpected event")
            title = course_title(card, event)
            rows.append(course(card, event, title))
        except (ValueError, KeyError, TypeError, OverflowError, AttributeError):
            skipped.append(title)
    if not rows:
        raise ValueError("No verifiable course details")
    return rows, last, skipped


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.port not in (None, 443) or actual.username is not None
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) !=
               sorted(parse_qsl(expected.query, keep_blank_values=True))):
        raise ValueError("Source redirected to a different page or query")
    return body.decode("utf-8", "replace")


def read_page(url):
    page = fetch_text(url, allowed_hosts=[HOST], timeout=15, max_bytes=1500000)
    return re.sub(r'<!--.*?-->|<template\b.*?</template>|<script\b(?![^>]*type="application/ld\+json").*?</script>',
                  "", page, flags=re.I | re.S)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--categories", action="store_true")
    parser.add_argument("--category", help="category code or exact label from --categories")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        if args.page < 1 or (args.category is not None and not plain(args.category)):
            raise Invalid("Use positive pages and published categories")
        if args.categories and (args.page != 1 or args.category):
            raise Invalid("List categories separately")
        label = None
        if args.category and not re.fullmatch(SLUG, args.category):
            menu, selected = categories(read_page(BASE))
            label = plain(args.category)
            matches = [key for key, name in menu.items() if label == plain(name)]
            if selected or len(matches) != 1:
                raise Invalid("Supply a unique published category. See --categories.")
            args.category = matches[0]
        url = page_url(args.page, args.category)
        page = read_page(url)
        skipped = []
        menu, selected = categories(page, skipped if args.categories else None)
        if (selected != ([args.category] if args.category else [])
                or (label and plain(menu.get(args.category)) != label)):
            raise Invalid("Unknown or ignored category. See --categories.")
        if args.categories:
            rows = [dict(code=key, label=label) for key, label in menu.items()]
            latest, last = None, 1
        else:
            rows, last, skipped = parse(page, args.page, args.category)
            latest = max((row["start"] for row in rows), default=None)
        meta = provenance(url, OWNER, latest_data=latest, licence="No open licence identified")
        total = len(rows) + len(skipped) if last == 1 else None
        notice = NOTICE if rows else "No events to show"
        if any(row.get("offer_range_nzd") for row in rows):
            notice += " Where a range is given, the displayed fee is its lower end. Quote both amounts."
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
        message = str(exc)
        if code == 4 and args.category:
            message += " Category unverified. Check the code with --categories when access resumes."
        return error_envelope(code, message, provenance(url, OWNER), retry_after=exc.retry_after)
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
                if row["offer_range_nzd"]:
                    print("  Published offer range NZD ${low} to ${high}".format(**row["offer_range_nzd"]))
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
