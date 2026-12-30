#!/usr/bin/env python3
"""Read one page of Playtech NZ product search results."""
import argparse
from decimal import Decimal
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

BASE = "https://playtech.co.nz"
SEARCH = BASE + "/search"
SIZE = 12
MONEY = r"\$([0-9]{1,3}(?:,[0-9]{3})*\.[0-9]{2})"
NOTE = ("Personal viewing only. Undated NZD listing prices include GST unless stated. "
        "Check title and starting price before quoting. Unlabelled availability is unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", " ", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(value):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", value)).split())


def card(block, position):
    if "\ufffd" in block:
        raise ValueError("Invalid product text")
    path, pos, title = re.findall(
        r'<a class="product-card__title [^"]*" href="(/products/[a-zA-Z0-9_%.-]+)\?_pos=(\d+)[^"]*">(.*?)</a>',
        block, re.S)[0]
    if int(pos) != position or not clean(title) or block.count('class="product-card__title ') != 1:
        raise ValueError("Unexpected product or search position")
    price, = re.findall(r'<div class="price [^"]*"\s*>(.*?)</div>', block, re.S)
    # The current amount uses price__regular even on sale. Read accessible labels.
    match = re.fullmatch(r"(Sale price )?(From )?" + MONEY + r"(?: Regular price " + MONEY + r")?", clean(price))
    if not match:
        raise ValueError("Unknown price format")
    sale, starting, amount, regular = match.groups()
    if bool(sale) != bool(regular) or bool(sale) != ('price--on-sale' in block):
        raise ValueError("Incomplete sale price")
    if regular and Decimal(amount.replace(",", "")) >= Decimal(regular.replace(",", "")):
        raise ValueError("Sale price contradicts regular price")
    if re.search(r"<(?:s|del|strike)\b|line-through", price.split("Regular price", 1)[0], re.I):
        raise ValueError("Withdrawn price")
    media, content = block.split('<div class="product-card__content ', 1)
    badges = [clean(x) for x in re.findall(r'<span class="badge [^"]*"[^>]*>(.*?)</span>', media, re.S)]
    if not content or '<div class="badges ' not in media:
        raise ValueError("Missing card labels")
    stock = [label for label in badges + [clean(title)]
             if re.search(r"\b(in stock|out of stock|sold out|pre ?order|back ?order)\b", plain(label))]
    for attrs, body in re.findall(r"<button\b([^>]*)>(.*?)</button>", media, re.S | re.I):
        if (re.search(r"(?:^|\s)disabled(?:\s|=|$)", attrs, re.I)
                and not re.search(r"\bhidden\b|display\s*:\s*none|visibility\s*:\s*hidden", attrs, re.I)
                and plain(clean(body)) == "sold out" and "Sold Out" not in stock):
            stock.append("Sold Out")
    specs = []
    for panel in re.findall(r'<scroll-shadow class="product-card__spec\b[^"]*"[^>]*>(.*?)</scroll-shadow>', content, re.S):
        for value, label in re.findall(r'>([^<>]+)<p\b[^>]*>([^<>]+)</p>', panel):
            if clean(value) and clean(label):
                specs.append(dict(label=clean(label), value=clean(value)))
    return dict(position=position, title=clean(title), url=BASE + path, price_nzd=amount.replace(",", ""),
                from_price=bool(starting), regular_nzd=regular.replace(",", "") if regular else None,
                badges=badges, availability_labels=stock or None, specifications=specs)


def parse(text, query, page, skipped=None):
    if skipped is None:
        skipped = []
    if ('</html>' not in text or 'Shopify.currency = {"active":"NZD"' not in text):
        raise ValueError("Incomplete page or unexpected currency")
    text = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", text, flags=re.S | re.I)
    heading, = re.findall(r"<title>(.*?)</title>", text, re.S)
    match = re.fullmatch(r'Search: ([\d,]+) results? found for "(.*)"(?: – Page (\d+))? – Playtech', clean(heading))
    if not match or match[2] != query or int(match[3] or 1) != page:
        raise ValueError("Unverified search heading or page")
    total = int(match[1].replace(",", ""))
    offset = SIZE * (page - 1)
    if offset + SIZE >= total and re.search(
            r"""\srel\s*=\s*(?:["'][^"'<>]*\s|["']?)next(?=[\s"'/>])""", text, re.I):
        raise ValueError("Unexpected next page")
    blocks = text.split('<div class="card product-card ')[1:]
    outage = (r"\b(?:search|service) (?:is )?(?:(?:temporarily|currently) )?unavailable\b"
              r"|unable to load|under maintenance")
    if not total and not blocks:
        panel, = re.findall(r'<div\b[^>]*\sid="ProductGridContainer"[^>]*>\s*'
                            r'<div class="empty-state\b[^"]*"[^>]*>.*?</div>\s*</div>\s*</div>', text, re.S)
        expected = f"No results found for “{query}” Check the spelling or use a different word or phrase."
        if ("\ufffd" in text or re.search(outage, clean(text.replace(heading, "").replace(panel, "")), re.I)
                or clean(panel) != expected or text.count('id="ProductGridContainer"') != 1
                or re.search(r"<[^>]*(?:\bhidden\b|display\s*:\s*none|visibility\s*:\s*hidden)", panel, re.I)
                or re.search(r"""<a\b[^>]*href=['"]/products/|[?&]page=\d+|product-card__title|<motion-list""", text, re.I)):
            raise ValueError("Inconsistent empty search")
        if page > 1:
            raise Invalid("Page beyond last search result")
        return [], 0
    if re.search(outage, clean(text.replace(heading, "")), re.I):
        raise ValueError("Search unavailable")
    if total and offset >= total and not blocks:
        raise Invalid("Page beyond last search result")
    if not blocks or len(blocks) != min(SIZE, total - offset):
        raise ValueError("Incomplete product list")
    rows = []
    for i, block in enumerate(blocks, offset + 1):
        block = block.split("</motion-list>", 1)[0]
        # A conflicting rank can indicate that we received the wrong page.
        rank = re.search(r'class="product-card__title [^"]*" href="[^"]+\?_pos=(\d+)', block)
        if rank and int(rank[1]) != i:
            raise ValueError("Unexpected product search position")
        try:
            rows.append(card(block, i))
        except (ValueError, IndexError) as exc:
            title = re.search(r'<a class="product-card__title [^"]*"[^>]*>(.*?)</a>', block, re.S)
            name = clean(title[1]) if title else ""
            reason = str(exc) if isinstance(exc, ValueError) else "Missing product link"
            skipped.append(f"Position {i} {name or '(unidentified)'}: {reason}")
    if not rows:
        raise ValueError("No readable product cards")
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Duplicate search result")
    return rows, total


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="product keywords or model")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url = SEARCH

    def meta():
        return provenance(url, "Playtech", licence="Personal non-commercial viewing only")

    try:
        args = parser.parse_args(argv)
        query = " ".join(args.query.split())
        if not query or args.page < 1:
            raise Invalid("Enter keywords and a positive page number")
        url += "?" + urlencode(dict(type="product", q=query, page=args.page))
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=["playtech.co.nz"], timeout=15, max_bytes=2_000_000)
        requested, landed = urlsplit(url), urlsplit(final)
        query_args = {key: values for key, values in parse_qs(landed.query, keep_blank_values=True).items()
                      if not key.startswith("utm_")}
        if args.page == 1:
            query_args.setdefault("page", ["1"])
        if (landed.netloc != requested.netloc or landed.path.rstrip("/") != requested.path
                or query_args != parse_qs(requested.query)):
            raise ValueError("Redirect changed the product search")
        text = body.decode("utf-8", "replace")
        skipped = []
        rows, total = parse(text, query, args.page, skipped)
        more = args.page * SIZE < total
        return result_envelope(rows, dict(meta(), page=args.page, returned=len(rows), total=total,
                                          partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                                          next_page=args.page + 1 if more else None,
                                          paging_complete=len(rows) == total,
                                          note=NOTE if rows else "No products listed. Availability unknown. " + NOTE))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, IndexError) as exc:
        return error_envelope(6, f"Could not verify Playtech results ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("Playtech page", info["page"], "•", info["returned"], "of", info["total"],
              "• next page", info["next_page"] or "none")
        print(info["note"])
        if info["partial"]:
            print("Skipped", info["skipped_count"], *info["skipped"])
        for r in data["results"]:
            print(r["position"], r["title"], "•", "From NZD" if r["from_price"] else "NZD", r["price_nzd"],
                  "regular NZD " + r["regular_nzd"] if r["regular_nzd"] else "")
            print("Availability", " / ".join(r["availability_labels"] or ["unknown"]), r["url"])
            if r["badges"]:
                print("Badges", " / ".join(r["badges"]))
            for spec in r["specifications"]:
                print(spec["label"], spec["value"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
