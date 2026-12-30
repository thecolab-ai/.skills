#!/usr/bin/env python3
"""Read depot LPG price lists from KiwiGas in Canterbury, New Zealand."""
import argparse
from collections import Counter
import html
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

BASE = "https://kiwigas.co.nz/"
DEPOTS = {"islington": ("islington-christchurch", "Christchurch"), "rangiora": ("rangiora", "Rangiora")}
SURCHARGE = BASE + "temporary-variable-surcharges/"
NOTICE = ("NZD per bottle at the depot. Refill prices include GST. Purchase table does not specify GST. "
          "KiwiGas warns of a variable surcharge on invoices. Surcharge amount, final price, "
          "stock and price dates unknown. Excludes delivery and swaps.")


class Invalid(ValueError):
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


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def depot_name(value):
    name = plain(value)
    return "islington" if name in ("christchurch", "islington christchurch") else name


def depot_details(page, city):
    # Only use the two blocks under the station heading. Both depots appear in the footer.
    header = page.split("</h1>", 1)[1].split('href="tel:', 1)[0].split("</section>", 1)[0]
    blocks = re.findall(r'<div\b[^>]*class="ct-text-block"[^>]*>((?:[^<]|<br\s*/?>)*)</div>', header)
    if len(blocks) != 2:
        return None, None
    hours, address = map(text, blocks)
    clock = r"(?:0?[1-9]|1[0-2])(?:[.:][0-5]\d)?[AP]M"
    if not re.fullmatch(fr"{clock} [-–] {clock} Sat: {clock} [-–] {clock}", hours):
        hours = None
    location = re.fullmatch(r"\d+ .+, ([^,]+) \d{4}", address)
    if location and location[1] != city:
        # A header for another station cannot establish this station's hours.
        return None, None
    if not location:
        address = None
    return hours, address


def read_size(value):
    value = value.strip()
    match = re.fullmatch(r"<(b|strong|em|span)>([^<]*)</\1>", value)
    if match:
        value = match[2]
    return "" if "<" in value else text(value)


def size_key(size):
    # Keep the printed label in results but compare equivalent kg amounts alike.
    if not re.fullmatch(r"[1-9]\d*(?:\.\d+)?kg", size):
        return None
    amount = size.removesuffix("kg")
    return amount.rstrip("0").rstrip(".") if "." in amount else amount


def columns(block, action):
    # Both columns use explicit separators. Keep empty entries in position.
    _, body = block.split(f"What size bottles do you {action}?")
    pairs = re.findall(r'<div [^>]*class="ct-text-block"[^>]*>\s*'
                             r'((?:<div>(?:(?!</?div).)*</div>\s*)+(?:<br>)?)\s*</div>\s*'
                             r'<div [^>]*class="ct-text-block"[^>]*>((?:(?!</?div).)*)</div>', body, re.S)
    (left, right), = pairs
    sizes = [read_size(x) for x in re.findall(r"<div>(.*?)</div>", left, re.S)]
    amounts = right.strip().split("<br>")
    if left.endswith("<br>") and amounts[-1] == "":
        amounts.pop()
    return sizes, amounts


class PagingGuard(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if any(k == "rel" and v and "next" in v.casefold().split() for k, v in attrs):
            raise ValueError("Unexpected pagination")


def parse(page, url, city):
    guard = PagingGuard()
    guard.feed(page)
    guard.close()
    require(page.count("</html>") == 1,
            "Truncated or paginated depot page")
    require(re.findall(r'<link rel="canonical" href="([^"]+)"', page) == [url], "Wrong depot URL")
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    require(text(title) == city + " Gas refill station", "Wrong depot name")
    intro, rest = page.split(">Gas bottle refill prices</h2>")
    refill, rest = rest.split(">Gas bottles for sale</h2>")
    purchase, _ = rest.split("</section>", 1)
    require("A temporary surcharge applies to all invoices" in text(intro)
            and "GST inc." in text(refill) and "* Price will vary based on current Surcharges" in text(refill)
            and f'href="{SURCHARGE}"' in refill and "Reconditioned and certified filled second hand bottles" in text(purchase)
            and "** New 18kg bottle" in text(purchase), "Check price and surcharge conditions")
    rows, skipped, unreadable = [], [], []
    for action, block in (("refill", refill), ("sell", purchase)):
        service = "refill" if action == "refill" else "purchase"
        try:
            sizes, amounts = columns(block, action)
        except ValueError:
            unreadable.append(service)
            continue
        counts = Counter(map(size_key, sizes))
        if len(sizes) != len(amounts):
            skipped.extend(f"{service} {s or i} (unaligned columns)" for i, s in enumerate(sizes, 1))
            continue
        for position, (size, raw) in enumerate(zip(sizes, amounts), 1):
            price = re.fullmatch(r"\$([1-9]\d*(?:\.\d{2})?)\s*(\*{1,2})?", raw.strip())
            kg = size_key(size)
            expected = "*" if action == "refill" and kg == "45" else (
                "**" if action == "sell" and kg == "18" else None)
            if kg is None or counts[kg] > 1 or not price or price[2] != expected:
                skipped.append(f"{service} {size or f'position {position}'} (check size, price or footnote)")
                continue
            if action == "refill":
                note = "Price varies with current surcharges" if expected else None
            else:
                note = "New bottle" if expected else "Reconditioned and certified filled second hand bottle"
            rows.append(dict(service=service, bottle_size=size, listed_nzd=price[1], note=note))
    require(rows, "No verifiable prices")
    return rows, skipped, unreadable


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"kiwigas.co.nz"}, timeout=15, max_bytes=500_000,
        expect_json=False)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.hostname != requested.hostname
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or received.query):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("depot", choices=DEPOTS, type=depot_name, help="Islington (Christchurch) or Rangiora")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        depot = parser.parse_args(argv).depot
        path, city = DEPOTS[depot]
        url += f"lpg-gas-refill-{path}/"
        page = fetch_page(url)
        rows, skipped, unreadable = parse(page, url, city)
        hours, address = depot_details(page, city)
        meta = provenance(url, "KiwiGas", licence="© KiwiGas. All rights reserved.")
        meta.update(depot=depot, hours=hours, address=address,
                    latest_data=None, total=None if unreadable else len(rows) + len(skipped),
                    returned=len(rows), unreadable_sections=unreadable,
                    partial=bool(skipped or unreadable), skipped_count=len(skipped), skipped=skipped, paging_complete=True,
                    notice=NOTICE, surcharge_url=SURCHARGE)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, "KiwiGas"))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, "KiwiGas"), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify KiwiGas depot prices. {exc}", provenance(url, "KiwiGas"))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print("KiwiGas", m["depot"].title(), m["returned"], "of", m["total"] if m["total"] is not None else "unknown", "prices")
        if m["address"]:
            print(m["address"])
        if m["hours"]:
            print("Listed hours", m["hours"])
        print(m["notice"])
        if m["unreadable_sections"]:
            print("Partial. Unreadable sections with unknown size counts:", *m["unreadable_sections"])
        if m["skipped"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["service"], row["bottle_size"], "$" + row["listed_nzd"], row["note"] or "")
        print(SURCHARGE)
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
