#!/usr/bin/env python3
"""Read the avocado box listings at The Avo Tree NZ."""
import unicodedata
import argparse
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

# A rel attribute can contain several space-separated link types.
NEXT_PAGE = re.compile(r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)next(?=[\s"'/>])""", re.I)
URL = "https://theavotree.co.nz/shop-avocados/"
CARD_HEADING = r'<h3\b[^>]*\sclass="avotree-avocado-card-title(?=["\s])[^>]*>(.*?)</h3>'
OWNER = "The Avo Tree Limited"
NOTE = ("NZD per box including GST. Shop now is a button label only. Stock, dispatch, shipping "
        "and price update date unknown. No extra discount inferred from subscription badges.")


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"theavotree.co.nz"}, timeout=15, max_bytes=900_000)
    if final.split("#", 1)[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("missing or repeated " + pattern[:35])
    return matches[0]


def card_data(tag, body, notices):
    def attr(name):
        return html.unescape(one(fr'data-{name}="([^"]+)"', tag)).strip()

    title = attr("item-title")
    heading = one(CARD_HEADING, body)
    link = one(r'<a href="(https://theavotree\.co\.nz/product/[a-z0-9-]+/?)"', heading)
    variety = attr("item-type")
    if (clean(heading) != title or not variety or variety not in title
            or set(re.findall(r'<a href="([^"]+)"', body)) != {link}):
        raise ValueError("box title or product links disagree")
    details = clean(one(r'<div\b[^>]*\bcustom-scroll\b[^>]*>(.*?)</div>\s*<label', body))
    if not details:
        raise ValueError("empty box details")
    # Match each displayed amount to the named price span. The box name
    # itself may contain the old price during a sale.
    amounts = re.findall(r'<span\s+class="(avotree-price(?:-regular|-sale)?)\b[^"]*"[^>]*>\s*'
                         r'<span class="woocommerce-Price-amount[^>]*><bdi>(.*?)</bdi>', body, re.S)
    prices = {}
    for kind, raw in amounts:
        match = re.fullmatch(r"\$\s*([0-9]+\.[0-9]{2})", clean(raw))
        if not match or kind in prices or Decimal(match[1]) <= 0:
            raise ValueError("invalid or duplicate price")
        prices[kind] = match[1]
    current = prices["avotree-price-sale"]
    previous = prices.get("avotree-price-regular")
    if previous and Decimal(previous) <= Decimal(current):
        raise ValueError("sale price contradicts regular price")
    sort_price = attr("item-price")
    if (body.count("<bdi>") != len(amounts) or not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", sort_price)
            or Decimal(sort_price) != Decimal(current)):
        raise ValueError("unverified listing price")
    badge = clean(one(r'<a\b[^>]*class="avotree-subscribe-badge[^"]*"[^>]*>(.*?)</a>', body))
    if not badge.startswith("Subscribe"):
        raise ValueError("unexpected subscription label")
    stock, season = attr("out-of-stock"), attr("out-of-season")
    state = clean(one(r'<(?:a|p)\b[^>]*class="(?:avotree-shopnow-btn|avotree-caption|'
                      r'avotree-out-of-season-txt)\b[^"]*"[^>]*>(.*?)</(?:a|p)>', body))
    expected = {("0", "0"): "Shop now", ("1", "0"): "OUT OF STOCK",
                ("1", "1"): "OUT OF SEASON", ("0", "1"): "OUT OF SEASON"}
    if expected.get((stock, season)) != state:
        raise ValueError("stock flags and label disagree")
    notice = notices.get(attr("item-type-id")) if season == "1" else None
    return dict(box=title, variety=variety, box_details=details, one_off_nzd=current,
                crossed_out_nzd=prices.get("avotree-price-regular"), subscription_nzd=prices["avotree-price"],
                subscription_label=badge, listing_state=state, season_badge=notice, url=link)


def parse(page):
    """Keep the original rows, skips and banner interface."""
    return parse_catalogue(page)[:3]


def parse_catalogue(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if (one(r'<link rel="canonical" href="([^"]+)"', page) != URL or not page.rstrip().endswith("</html>")
            or NEXT_PAGE.search(page)):
        raise ValueError("unexpected, incomplete or paged shop")
    banner = clean(one(r'alt="Top Notification Link"[^>]*>(.*?)</a>', page))
    grid = one(r'id="avotree-list-products-container"[^>]*>(.*?)</main>', page)
    if "\ufffd" in page.replace(grid, "", 1):
        raise ValueError("damaged shop page")
    grid = re.sub(r"<(style|script)\b.*?</\1>", "", grid, flags=re.S)
    if not banner or re.search(r"page-numbers|load[ -]more|data-next-page", grid, re.I):
        raise ValueError("missing banner or additional pages")
    # The shop can replace its out-of-season text using a variety-specific CSS badge.
    styles = "\n".join(re.findall(r"<style\b[^>]*>(.*?)</style>", page, re.S))
    rules = re.findall(r'''\[data-item-type-id=["'](\d+)["']\]\s*\.avotree-out-of-season-txt::after\s*'''
                       r'''\{\s*content:\s*["']([^"']+)["']''', styles)
    if len(dict(rules)) != len(rules) or styles.count(".avotree-out-of-season-txt::after") != len(rules):
        raise ValueError("unrecognised season badges")
    if grid.strip() == "</div>" and not re.search(
            r"/product/|data-item-title=|unavailable|unable to load|maintenance|failed to load|access denied", page, re.I):
        return [], [], banner, 0
    cards = re.split(r'(<div class="avotree-item-product\b[^>]*>)', grid)
    count = len(cards) // 2
    if not count or count < grid.count("data-item-title=") or count < grid.count('class="avotree-avocado-card-title'):
        raise ValueError("incomplete catalogue")
    skipped, candidates = [], {}
    for pos, (tag, body) in enumerate(zip(cards[1::2], cards[2::2]), 1):
        try:
            if "\ufffd" in tag or "\ufffd" in body:
                raise ValueError("damaged card text")
            if "avotree-voucher-card" in tag:
                heading = one(CARD_HEADING, body)
                if ('data-item-title="The Avo Tree Gift Voucher"' not in tag
                        or clean(heading) != "The Avo Tree Gift Voucher"
                        or one(r'<a href="([^"]+)"', heading) != "https://theavotree.co.nz/product/vouchers/"):
                    raise ValueError("unrecognised voucher card")
                continue
            row = card_data(tag, body, dict(rules))
        except (ValueError, KeyError) as exc:
            title = re.search(r'data-item-title="([^"]+)"', tag)
            heading = re.search(r"<h3\b[^>]*>(.*?)</h3>", body, re.S)
            name = html.unescape(title[1]) if title else clean(heading[1]) if heading else ""
            skipped.append(f"card {pos} {name}: {exc}")
            continue
        candidates.setdefault(row["url"].rstrip("/"), []).append((pos, row))
    rows = []
    for group in candidates.values():
        if len(group) == 1:
            rows.append(group[0][1])
        else:
            skipped.extend(f"card {pos} {row['box']}: repeated box link" for pos, row in group)
    if not rows and (skipped or count != 1 or cards[0].strip()
                     or re.search(r"unavailable|unable to load", grid, re.I)):
        raise ValueError("No verifiable boxes. " + " ".join(skipped[:2]))
    box_count = sum("avotree-voucher-card" not in tag for tag in cards[1::2])
    return rows, skipped, banner, box_count


def weight_spacing(value):
    return re.sub(r"(?<=\d) (?=k?g\b)", "", plain(value))


def matches_box(row, words):
    label = plain(row["box"])
    for word in words:
        if re.fullmatch(r"\d+(?:\.\d+)?k?g", word):
            # Only literal weights, never estimate a total from a fruit count.
            pattern = r"(?<![\d.])" + re.escape(word) + r"\b"
            if not any(re.search(pattern, weight_spacing(row[k])) for k in ("box", "box_details")):
                return False
        elif re.fullmatch(r"\$?\d+", word):
            if not re.search(r"(?<!\d)" + re.escape(word) + r"(?!\d)", label):
                return False
        elif word not in label:
            return False
    return True


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--query", help="box label words or a printed weight, such as 5kg seconds")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.query is not None and not any(c.isalnum() for c in args.query):
            raise Invalid("Enter box label words")
        words = weight_spacing(args.query).split()
        page = fetch_text(URL)
        rows, skipped, banner, box_count = parse_catalogue(page)
        matches = [r for r in rows if matches_box(r, words)]
        if rows and not matches:
            if skipped:
                raise ValueError("No verified match in partial catalogue. " + " ".join(skipped[:2]))
            raise Invalid("No matching avocado box. Stock unknown.")
        meta = provenance(URL, OWNER)
        meta.update(banner=banner, currency="NZD", gst_included=True, warning=NOTE,
                    price_date=None, total_boxes=box_count, returned=len(matches),
                    skipped_count=len(skipped), skipped=skipped, partial=bool(skipped), paging_complete=True)
        if not rows:
            meta["warning"] += " No avocado boxes listed. Stock unknown."
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify shop: {exc}", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total_boxes"], "boxes, single listing")
        print(m["banner"])
        print(m["warning"])
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], *m["skipped"], sep="\n")
        for r in data["results"]:
            print(r["box"], r["listing_state"], r["season_badge"] or "", sep=" | ")
            print(r["box_details"])
            print("One-off", r["one_off_nzd"], "| Subscription", r["subscription_nzd"], r["subscription_label"])
            if r["crossed_out_nzd"]:
                print("Crossed out", r["crossed_out_nzd"])
            print(r["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
