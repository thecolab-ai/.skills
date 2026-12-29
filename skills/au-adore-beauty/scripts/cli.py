#!/usr/bin/env python3
"""Read one Adore Beauty Australia offer or clearance listing page."""
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch
from source_markup import unstruck_prices, visible_html

HOST = "www.adorebeauty.com.au"
BASE = "https://" + HOST
PATHS = {"offers": "/c/specials/offers.html", "clearance": "/c/specials/sale/clearance.html"}
SIZE = 50
PRICE = r"\$[0-9]+(?:\.[0-9]{1,2})?"
RANGE = rf"{PRICE}(?: - {PRICE})?"
NOTE = ("One AU page. AUD display prices only. No price date, stock, shade or checkout confirmation. "
        "Filters apply to this page only. Results can move between requests.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def undot(text):
    """Match dotted initials such as M.A.C without changing decimal quantities."""
    return re.sub(r"\b[a-z](?:\.[a-z])+\b(?:\.(?=\s|$))?", lambda m: m.group().replace(".", ""), text)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())


def card(raw):
    if "\ufffd" in raw:
        raise ValueError("Unreadable product card")
    links = re.findall(r'<a href="([^"]+)"', raw)
    if len(links) != 1 or not re.fullmatch(re.escape(BASE) + r"/p/[a-z0-9-]+/[a-z0-9-]+\.html", links[0]):
        raise ValueError("Missing or unexpected product link")
    headings = re.findall(r"<h5\b[^>]*>(.*?)</h5>", raw, re.S)
    if len(headings) != 1 or not clean(headings[0]):
        raise ValueError("Missing product title")
    # Read the desktop price block. The same card includes a second mobile display.
    block = raw.split("</h5>", 1)[1].split("</div>", 1)[0]
    spans = re.findall(r"<span\b([^>]*)>(.*?)</span>", block, re.S)
    if not spans or clean(block) != " ".join(clean(v) for _, v in spans if clean(v)):
        raise ValueError("Unrecognised price block")
    amounts = {}
    for attrs, value in spans:
        label = clean(value)
        if not label:
            continue
        if re.fullmatch(r"Save [0-9]+%", label):
            if "saving_label" in amounts:
                raise ValueError("Repeated saving label")
            amounts["saving_label"] = label
            continue
        if label.startswith("Manufacturers RRP: "):
            key, label = "manufacturer_rrp", label.removeprefix("Manufacturers RRP: ")
        else:
            key = "crossed_out" if "line-through" in attrs else "display_price"
        if key == "display_price":
            unstruck_prices(value)
        if key in amounts or not re.fullmatch(RANGE, label):
            raise ValueError("Unrecognised or repeated price")
        amounts[key] = label
    if "display_price" not in amounts:
        raise ValueError("Missing displayed price")
    return dict(title=clean(headings[0]), url=links[0], currency="AUD", **amounts)


def parse(page, url, number):
    page = visible_html(page, prices=True)
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    before, _, after = page.partition("<p>Showing ")
    parts = re.split(r'id="category-product-card-([0-9]+)"', before)
    if ("</html>" not in page or "\ufffd" in parts[0] or "\ufffd" in after or
            re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [url]):
        raise ValueError("Unexpected or incomplete page")
    counts = re.findall(r"<p>Showing (.*?)</p>", page, re.S)
    if len(counts) != 1:
        raise ValueError("Missing page counts")
    match = re.fullmatch(r"([0-9]+) products of ([0-9]+)", clean(counts[0]))
    if not match:
        raise ValueError("Unknown page counts")
    shown, total = map(int, match.groups())
    remaining = total - SIZE * (number - 1)
    if (not shown and (total or number != 1)) or shown != min(SIZE, remaining):
        raise ValueError("Truncated or inconsistent listing")
    if not total and re.search(
            r"""<h5\b|category-product-card|rel\s*=\s*['"]next|[?&]p=2\b|unavailable|unable to load|maintenance|"""
            r"""\shidden\b|aria-hidden\s*=\s*['"]?true|display\s*:\s*none""", page, re.I):
        raise ValueError("Contradictory empty listing")
    if parts[1::2] != [str(i + 1) for i in range(shown)]:
        raise ValueError("Missing or repeated product card")
    rows, skipped, seen = [], [], set()
    for i, block in enumerate(parts[2::2], 1):
        try:
            row = card(block)
            if row["url"] in seen:
                raise ValueError("Repeated product link")
        except ValueError as exc:
            skipped.append(f"card {i} ({exc})")
            continue
        seen.add(row["url"])
        rows.append(row)
    if shown and not rows:
        raise ValueError("No readable product cards")
    return rows, total, skipped


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("listing", choices=sorted(PATHS))
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--query", help="filter this page by brand or title substring")
    parser.add_argument("--json", action="store_true")
    url = BASE + PATHS["offers"]

    def meta():
        return provenance(url, "Adore Beauty", licence="Commercial use requires written consent")

    try:
        args = parser.parse_args(argv)
        if args.page < 1 or (args.query is not None and not plain(args.query)):
            raise Invalid("Use a positive page number and a nonblank keyword")
        url = BASE + PATHS[args.listing] + (f"?p={args.page}" if args.page > 1 else "")
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=4_000_000)
        if final != url:
            raise ValueError("Redirected to a different page")
        page = raw.decode("utf-8", "replace")
        rows, total, skipped = parse(page, url, args.page)
        warning = f"Skipped {len(skipped)}: " + ", ".join(skipped) if skipped else ""
        term = plain(args.query or "")
        initials = undot(term)
        matches = []
        for row in rows:
            title = plain(row["title"])
            if term in title or initials in undot(title):
                matches.append(row)
        if not total:
            warning = "No products listed. Availability unknown."
        last = args.page * SIZE >= total
        info = dict(meta(), total=total, on_page=len(rows) + len(skipped), returned=len(matches),
                    skipped_count=len(skipped), skipped=skipped, warning=warning,
                    page=args.page, next_page=None if last else args.page + 1,
                    paging_complete=last, partial=len(rows) < total, scope=NOTE)
        if total and not matches:
            if skipped:
                return error_envelope(6, "No verified match. " + warning, info)
            return error_envelope(2, f"No match among readable cards on page {args.page} "
                                  f"({len(rows)} of {total} listings).", info)
        return result_envelope(matches, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Unverified listing: {exc}", meta())


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(info["source_url"], "retrieved", info["retrieved_at"])
        print(f"Page {info['page']} has {info['on_page']} of {info['total']}. Returned {info['returned']}.", NOTE)
        if info["warning"]:
            print(info["warning"])
        if info["next_page"]:
            print("Next page", info["next_page"])
        for row in data["results"]:
            print(row["title"], "AUD", row["display_price"])
            if "saving_label" in row:
                print(" ", row["saving_label"])
            if "crossed_out" in row:
                print("  Crossed out", row["crossed_out"])
            if "manufacturer_rrp" in row:
                print("  Manufacturer RRP", row["manufacturer_rrp"])
            print(" ", row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
