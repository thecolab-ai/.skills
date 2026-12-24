#!/usr/bin/env python3
"""Read public Sanford and Sons online product cards."""
import argparse
import unicodedata
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch

ROOT = "https://sanfordandsons.co.nz"
URL = ROOT + "/buy-fish-and-seafood"
LICENCE = "© Sanford Ltd. Personal use only."
CARD = '<div class="gpu perspective flex">'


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


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())



def weights(label):
    return set(re.findall(r"\b\d+(?:\.\d+)?\s*(?:kg|g)\b", label.casefold()))


def product(card):
    (slug, inner), = re.findall(r'<a class="no-drag" href="/product/([a-z0-9-]+)">(.*?)</a>', card, re.S)
    if text(card) != text(inner):
        raise ValueError("Unrecognised product content")
    badges = text(inner.split("<span", 1)[0])
    if not re.fullmatch(r"(?:Subscription available Subscription ?)?(?:Out of Stock)?", badges):
        raise ValueError("Unexpected product label")
    fields = re.findall(r'<span class="([^"]+)">(.*?)</span>', inner, re.S)
    if [key for key, _ in fields] != ["text-lg font-medium", "translate-z-100 text-xs", "text-lg"]:
        raise ValueError("Changed product fields")
    name, pack, price = [text(value) for _, value in fields]
    if (not name or not pack or not re.fullmatch(r"\$\d+\.\d\d", price)
            or text(inner) != " ".join(filter(None, (badges, name, pack, price)))):
        raise ValueError("Invalid product name, pack or price")
    warning = None
    if weights(name) and weights(name) != weights(pack):
        warning = "Name and pack have different weight labels. Actual pack weight unknown."
    return dict(name=name, pack=pack, price_nzd=price[1:], stock_label="Out of Stock" if "Out of Stock" in badges else None,
                product_url=ROOT + "/product/" + slug, warning=warning)


def parse(page):
    empty_page.no_next_page(page)
    page = re.sub(r"<(script|style|svg)\b.*?</\1>", "", page, flags=re.I | re.S)
    if (page.count("</html>") != 1 or "\ufffd" in page
            or re.search(r"\b(?:next page|load more|show more)\b", text(page), re.I)):
        raise ValueError("Incomplete page")
    grid, = re.findall(r'<div class="grid grid-cols-1 gap-x-6 gap-y-6 [^"]*">(.*?)<div>Back to the top</div>',
                       page, re.S)
    before, *cards = grid.split(CARD)
    if (text(before) or not cards or page.count('href="/product/') != len(cards)
            or page.count(CARD) != len(cards) or page.count('class="translate-z-100 text-xs"') != len(cards)):
        raise ValueError("Incomplete grid")
    rows = [product(card) for card in cards]
    if len({r["product_url"] for r in rows}) != len(rows):
        raise ValueError("Repeated product")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", nargs="?", help="part of a product name")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, "Sanford and Sons", licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        query = plain((args.query or "").strip())
        if args.query is not None and not query:
            raise InputError("Supply a non-empty product name")
        page = nzfetch.fetch_text(URL, allowed_hosts={"sanfordandsons.co.nz"}, timeout=16, max_bytes=2_500_000, same_page=True)
        rows = parse(page)
        selected = [r for r in rows if query in plain(r["name"])]
        if not selected:
            raise InputError("No matching online product. Availability unknown.")
        return result_envelope(selected, dict(meta(), total=len(selected), listed=len(rows), latest_data=None,
                                              timezone="Pacific/Auckland", paging_complete=True,
                                              warning="Undated online prices in NZD per listed pack including GST. "
                                                      "Delivery and packaging extra. A missing stock label means "
                                                      "unknown. No in-store or current availability confirmed."))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Cannot verify product coverage, packs or prices. Check the source.", meta())


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**info))
        print("{total} of {listed} products | {licence}".format(**info))
        print(info["warning"])
        for row in result["results"]:
            print("{name} | {pack} | NZD {price_nzd}".format(**row),
                  row["stock_label"] or "stock unknown", row["product_url"], sep=" | ")
            if row["warning"]:
                print(row["warning"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
