#!/usr/bin/env python3
"""Read Festool Australia's redemption listing and both published claim periods."""
import argparse
from collections import Counter
from datetime import datetime
from decimal import Decimal
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.festool.com.au"
ROOT = f"https://{HOST}"
URL = ROOT + "/promotions/redemptions.html"
TERMS = ROOT + "/festool-australia-promotion-terms-conditions"
NOTE = ("The two claim rules use different starting dates. Final deadline, eligibility, bonus per item "
        "and stock unknown. Button text is from static HTML. Campaign time zone unspecified.")
CREDIT = "© Festool Australia, Euro Tooltechnic Pty Ltd. All rights reserved."
WITHDRAWN = re.compile(r"<(?:del|strike|s|template)\b|line-through|display\s*:\s*none|"
                       r"visibility\s*:\s*hidden|<[^>]*\shidden(?:[=>\s])", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=2000000)


class Paragraphs(HTMLParser):
    """Read visible paragraphs only, including the visibility of their enclosing sections."""

    def __init__(self, source):
        super().__init__()
        self.hidden = []
        self.rows = []
        self.parts = None
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in "area base br col embed hr img input link meta param source track wbr".split():
            return
        attrs = dict(attrs)
        if (self.hidden or tag in ("script", "style", "noscript") or WITHDRAWN.search(self.get_starttag_text())
                or attrs.get("aria-hidden") == "true"):
            self.hidden.append(tag)
            self.parts = None
        elif tag == "p":
            self.kind = attrs.get("class")
            self.parts = []

    def handle_data(self, data):
        if self.parts is not None:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in self.hidden:
            del self.hidden[len(self.hidden) - 1 - self.hidden[::-1].index(tag):]
        if tag == "p" and self.parts is not None:
            self.rows.append((self.kind, " ".join(" ".join(self.parts).split())))
            self.parts = None


def campaign(page, terms, today):
    offers = Paragraphs(page).rows
    heading, = [text for kind, text in offers if kind == "ft-seg-offer-h"]
    detail, = [text for kind, text in offers if kind == "ft-seg-terms"]
    rule, = [text for _, text in Paragraphs(terms).rows if text.startswith("Redemption Period:")]
    require(terms.count("</html>") == 1, "Incomplete general terms")
    dates = re.fullmatch(r"Buy (\d{2}/\d{2}/\d{4}) – (\d{2}/\d{2}/\d{4}), claim within ([1-9]\d*) days",
                         heading)
    require(dates, "Unknown campaign heading")
    start, end = [datetime.strptime(d, "%d/%m/%Y").date() for d in dates.group(1, 2)]
    require(start <= end, "Inconsistent campaign dates")
    purchase_days = int(dates[3])
    require(detail.startswith("All prices AUD and GST inclusive.") and
            f"qualifying purchases made {dates[1]} – {dates[2]}." in detail and
            "registered for the warranty first" in detail and
            f"redemption form within {purchase_days} days of purchase, with a copy of the invoice." in detail and
            detail.count("days") == 1, "Changed offer terms or GST")
    period = re.search(r"www\.festool\.com\.au/redemption within ([1-9]\d*) days \(([1-9]\d*) weeks\) "
                       r"of the campaign's end date\.", rule)
    require(rule.count("days") == 1 and "claims must be" in rule, "Unclear general timing")
    require(period and int(period[1]) == 7 * int(period[2]), "Changed general claim conditions")
    return dict(purchase_start=start.isoformat(), purchase_end=end.isoformat(),
                offer_days_from_purchase=purchase_days, terms_days_from_campaign_end=int(period[1]),
                terms_url=TERMS, warranty_registration_first=True, invoice_required=True,
                final_claim_deadline=None, stale=end < today, future=start > today,
                date_check_zone="Australia/Sydney", note=NOTE)


def card(block):
    require(block.startswith('<li class="item product product-item">') and
            not WITHDRAWN.search(block) and "\ufffd" not in block, "Hidden or damaged listing")
    (url, name), = re.findall(r'<a class="product-item-link" href="([^"]+)">([^<>]+)</a>', block)
    number, = re.findall(r'<span class="item_num">Item No\. ([0-9]{6})</span>', block)
    name = " ".join(html.unescape(name).split())
    require(name and re.fullmatch(re.escape(ROOT) + r"/[a-z0-9-]+\.html", url) and
            re.findall(r'href="([^"]+)" class="product photo product-item-photo"', block) == [url] and
            re.findall(r'data-product-sku="([^"]+)"', block) == [number], "Conflicting link or item")
    (amount, label), = re.findall(
        r'data-price-amount="([0-9]+(?:\.[0-9]{1,2})?)" data-price-type="finalPrice"[^>]*>'
        r'\s*<span class="price">\$([0-9]{1,3}(?:,[0-9]{3})*\.[0-9]{2})</span>', block)
    price = label.replace(",", "")
    require(block.count('data-price-type="finalPrice"') == 1 and Decimal(price) == Decimal(amount) > 0,
            "Unverified price")
    (state, button), = re.findall(r'data-button-state="([^"]*)" disabled><span>([^<]+)</span></button>', block)
    require((state, button) in (("backorder", "Backorder"), ("", "Add to Cart")), "Unrecognised button")
    return dict(item=number, name=name, url=url, price_aud=price, gst_included=True, button_label=button)


def listing(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require(page.count("</html>") == 1 and page.count(f'rel="canonical" href="{URL}"') == 1
            and not re.search(r"""rel\s*=\s*['"]?next\b|class="pages\b""", page, re.I),
            "Different, paginated or incomplete listing")
    total, = re.findall(r'<span class="toolbar-number">([0-9]+)</span> Items', page)
    grid, = re.findall(r'<ol class="products list items product-items">(.*?)</ol>', page, re.S)
    blocks = re.findall(r"<li\b[^>]*>.*?</li>", grid, re.S)
    require(len(blocks) == int(total) == grid.count("</li>") == page.count('class="product-item-info"'),
            "Incomplete tool grid")
    rows, skipped = [], []
    for pos, block in enumerate(blocks, 1):
        try:
            rows.append((pos, card(block)))
        except ValueError:
            skipped.append(pos)
    items = Counter(re.findall(r'Item No\. ([0-9]{6})</span>', grid))
    urls = Counter(re.findall(r'<a class="product-item-link" href="([^"]+)"', grid))
    verified = []
    for pos, row in rows:
        if items[row["item"]] > 1 or urls[row["url"]] > 1:
            skipped.append(pos)
        else:
            verified.append(row)
    require(verified, "No verified tools")
    return verified, sorted(skipped)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("item", nargs="?", help="Six-digit Festool item number")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Festool Australia", licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        if args.item is not None and not re.fullmatch("[0-9]{6}", args.item):
            raise Invalid("Use the six-digit Festool item number")
        page = fetch(URL)
        rows, skipped = listing(page)
        info = campaign(page, fetch(TERMS), datetime.now(ZoneInfo("Australia/Sydney")).date())
        matches = [r for r in rows if args.item is None or r["item"] == args.item]
        meta = provenance(URL, "Festool Australia", licence=CREDIT, latest_data=info["purchase_start"])
        meta.update(**info, total=len(rows)+len(skipped), returned=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped_positions=skipped)
        if not matches:
            require(not skipped, "No verified match in incomplete listing")
            raise Invalid("No matching item on the redemption page")
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Australia/Sydney time zone"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, OverflowError) as exc:
        code, message = 6, f"Cannot verify Festool listing or terms ({exc})"
    return error_envelope(code, message, meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
    else:
        print(URL, m["retrieved_at"], m["returned"], "of", m["total"], "tools on one page")
        print("Purchases", m["purchase_start"], "to", m["purchase_end"], "checked in", m["date_check_zone"])
        if m["stale"] or m["future"]:
            print("Outside purchase window")
        print("Offer", m["offer_days_from_purchase"], "days from purchase, warranty registration first, invoice required")
        print(TERMS, m["terms_days_from_campaign_end"], "days from campaign end")
        print(NOTE)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], "positions", m["skipped_positions"])
        for row in doc["results"]:
            print(row["item"], row["name"], "AUD", row["price_aud"], "incl GST", row["button_label"], row["url"])
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
