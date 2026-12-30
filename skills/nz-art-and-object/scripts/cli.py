#!/usr/bin/env python3
"""Find Art+Object NZ auctions and read one page of a sale's published lot prices."""
import argparse
from collections import Counter
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Art+Object"
HOST = "artandobject.co.nz"
BASE = "https://" + HOST
ARCHIVE = BASE + "/auction-archive"
PAGE_SIZE = 28
NUMBER = r"[0-9]+(?:\.[0-9]+)?"
AMOUNT = r"\$(?:[1-9][0-9]{0,2}(?:,[0-9]{3})+|[1-9][0-9]*)"
NOTICE = ("NZD. Art+Object labels prices realised as including buyer’s premium and GST. "
          "An estimate alone gives no sale outcome. Coverage is one catalogue page.")


import html, re, unicodedata


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_reply(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=3000000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def fetch(url):
    raw = fetch_reply(quote(url, safe=":/"))
    raw = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", " ", raw, flags=re.I | re.S)
    page = " ".join(raw.split())
    if not page.endswith("</html>") or re.findall(r'<link rel="canonical" href="([^"]+)">', page) != [url]:
        raise ValueError("unexpected or incomplete page")
    return page


def clean(text):
    value = " ".join(unescape(text).split())
    if not value or "\ufffd" in value or not value.isprintable():
        raise ValueError("missing or unreadable text")
    return value


def sale_date(label):
    day = datetime.strptime(re.sub(r"(?<=\d)(st|nd|rd|th) ", " ", label), "%d %B %Y")
    return day.date().isoformat()


def unique(entries, skipped, key, link):
    codes = Counter(row.get(key) for row in entries + skipped)
    urls = Counter(row.get(link) for row in entries + skipped)
    rows = []
    for row in entries:
        if codes[row[key]] > 1 or urls[row[link]] > 1:
            skipped.append({key: row[key], link: row[link], "reason": "duplicate identifier or URL"})
        else:
            rows.append(row)
    return rows, skipped


def archive(page):
    cards = re.findall(r'<a href="([^"]*)" class="item row [^"]*" data-auction-index="(\d+)">(.*?)</a>', page)
    heading = '<h1 class="secondary-heading">Auction Archive</h1>'
    if (heading not in page
            or not cards
            or page.count('data-auction-index=') != len(cards)
            or page.count('class="slide swiper-slide"') != len(cards)
            or 'class="next-page"' in page):
        raise ValueError("archive list or coverage changed")
    entries, skipped = [], []
    for i, (url, index, card) in enumerate(cards):
        if str(i) != index:
            raise ValueError("archive sequence changed")
        ids = re.findall(r'column-number">No\. (' + NUMBER + r')</div>', card)
        number = ids[0] if len(ids) == 1 else None
        try:
            if not re.fullmatch(re.escape(BASE) + r"/auctions/[\w-]+", url):
                raise ValueError("unexpected auction link")
            (mobile, title, label), = re.findall(
                r'<div class="d-sm-none"> No\. ([^<]+) </div> ([^<]+) <div class="d-sm-none"> ([^<]+) </div>', card)
            if mobile != number or re.findall(r'column-date"> ([^<]+) </div>', card) != [label]:
                raise ValueError("conflicting auction details")
            entries.append(dict(sale=number, title=clean(title), sale_date=sale_date(label), auction_url=url))
        except ValueError as exc:
            skipped.append(dict(position=i+1, sale=number, reason=str(exc)))
    return unique(entries, skipped, "sale", "auction_url")


def catalogue_link(page):
    links = re.findall(r'<a href="([^"]+)" class="button bordered">View prices realised</a>', page)
    if not links:
        raise ValueError("no verified prices realised link on this auction")
    url, = links
    if not re.fullmatch(re.escape(BASE) + r"/catalogues/[\w-]+", url):
        raise ValueError("unexpected catalogue link")
    return url


def lot(card, number, url):
    if (not number or not url or "\ufffd" in unescape(card)
            or re.search(r'<(?:s|strike|del)\b|<[^>]+(?:\shidden\b|line-through|display:\s*none)', card, re.I)):
        raise ValueError("missing, withdrawn or damaged lot")
    (artist, href, title), = re.findall(
        r'<h2 class="artist">([^<]*)</h2> <h2 class="title"><a href="([^"]+)" '
        r'class="js-lot-details-button">([^<]+)</a></h2>', card)
    if href != url:
        raise ValueError("conflicting lot links")
    if card.count("<ul>") != 1 or card.count("<li>") != 1:
        raise ValueError("ambiguous lot pricing")
    note = re.search(r"<ul> <li>(Sold for an undisclosed amount|Currently under offer)</li> </ul>", card)
    if note:
        label, amount = note[1], None
    else:
        (label, amount), = re.findall(
            r'<ul> <li> <h6 class="senary-heading">([^<]+)(?:<svg class="tooltip-trigger".*?</svg>)?</h6> '
            r'<p>([^<]+)</p> </li> </ul>', card)
        if label == "Estimated Price":
            match = re.fullmatch(f"({AMOUNT}) - ({AMOUNT})", amount)
            if amount == "$ - $":
                amount = None
            elif not match or int(match[1][1:].replace(",", "")) > int(match[2][1:].replace(",", "")):
                raise ValueError("unknown estimate")
        elif label != "Price Realised" or not re.fullmatch(AMOUNT, amount):
            raise ValueError("unknown price format")
    return dict(lot=number, artist=clean(artist) if artist.strip() else None, title=clean(title), lot_url=url,
                price_label=label, price_display=amount, currency="NZD")


def catalogue(page, sale, base, current):
    (href, title, total), = re.findall(
        r'<h1 class="secondary-heading"><a href="([^"]+)">([^<]+)</a><sup>\(([0-9]+)\)</sup></h1>', page)
    (weekday, label), = re.findall(r'<h5 class="quinary-heading">([A-Za-z]+) ([^<]+) </h5>', page)
    stamp = sale_date(label)
    if (href != sale["auction_url"] or stamp != sale["sale_date"] or clean(title) != sale["title"]
            or datetime.fromisoformat(stamp).strftime("%A") != weekday):
        raise ValueError("catalogue disagrees with archive")
    total = int(total)
    (shown, pages), = re.findall(r"Showing page (\d+) of (\d+) pages?", page)
    pages = int(pages)
    expected_next = [f"{base}/p{current+1}"] if current < pages else []
    cards = page.split('<div class="col-sm-6 col-lg-3 item-container">')[1:]
    if (current != int(shown) or not 1 <= current <= pages
            or pages != max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
            or not total
            or re.findall(r'<a href="([^"]+)" class="next-page">', page) != expected_next
            or len(cards) != min(PAGE_SIZE, total - PAGE_SIZE * (current - 1))):
        raise ValueError("catalogue page count, position or navigation changed")
    entries, skipped = [], []
    for pos, part in enumerate(cards, 1):
        card, end, _ = part.partition("</div>")
        nums = re.findall(r'<h6 class="lot-number">No\. (' + NUMBER + r')</h6>', card)
        number = nums[0] if len(nums) == 1 else None
        urls = re.findall(r'<a href="(' + re.escape(BASE) + r'/lots/[\w-]+)" class="js-lot-details-button">', card)
        url = urls[0] if len(urls) == 2 and urls[0] == urls[1] else None
        try:
            if not end:
                raise ValueError("missing end of lot")
            entries.append(lot(card, number, url))
        except ValueError as exc:
            skipped.append(dict(position=pos, lot=number, lot_url=url, reason=str(exc)))
    rows, skipped = unique(entries, skipped, "lot", "lot_url")
    return rows, skipped, total, pages


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--year", type=int, help="archive year")
    parser.add_argument("--query", help="text in archive sale title")
    parser.add_argument("--sale", help="sale number from archive")
    parser.add_argument("--page", type=int, help="one catalogue page, default 1")
    parser.add_argument("--json", action="store_true")
    url = ARCHIVE
    try:
        args = parser.parse_args(argv)
        if args.sale is not None:
            if (not re.fullmatch(NUMBER, args.sale) or args.year is not None or args.query is not None
                    or (args.page is not None and not 1 <= args.page <= 999)):
                raise Invalid("Use a sale number with an optional positive page")
        elif args.page is not None or (args.query is not None and not plain(args.query)):
            raise Invalid("Use a nonblank archive query. Pages require a sale number")
        sales, skipped = archive(fetch(url))
        total = len(sales) + len(skipped)
        page = pages = 1
        context = {}
        if args.sale:
            matches = [s for s in sales if s["sale"] == args.sale]
            if not matches:
                if skipped:
                    raise ValueError("sale not verified in partial archive")
                raise Invalid("Unknown archive sale number")
            sale, = matches
            url = sale["auction_url"]
            base = catalogue_link(fetch(url))
            page = args.page or 1
            url = base if page == 1 else f"{base}/p{page}"
            rows, skipped, total, pages = catalogue(fetch(url), sale, base, page)
            context.update(auction=sale, notice=NOTICE,
                           missing_prices=sum(row["price_display"] is None for row in rows))
            latest = sale["sale_date"]
        else:
            rows = [s for s in sales if (args.year is None or int(s["sale_date"][:4]) == args.year)
                    and plain((args.query or "")) in plain(s["title"])]
            latest = max((s["sale_date"] for s in sales), default=None)
        meta = provenance(url, OWNER, latest_data=latest)
        meta.update(archive=ARCHIVE, total=total, returned=len(rows), page=page, pages=pages,
                    next_page=page+1 if page < pages else None, paging_complete=pages == 1,
                    partial=bool(skipped or context.get("missing_prices")), skipped_count=len(skipped), skipped=skipped, **context)
        if not rows:
            if skipped:
                return error_envelope(6, "No confirmed match in partial data", meta)
            return error_envelope(2, "No matching auctions", meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Art+Object data: {exc}", provenance(url, OWNER))


if __name__ == "__main__":
    result = lookup(sys.argv[1:])
    print(json.dumps(result, ensure_ascii=False))
    sys.exit(result.get("error", {}).get("code", 0))
