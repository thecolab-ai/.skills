#!/usr/bin/env python3
"""Find Oscar Wylee Australia frame pages and read the labelled millimetre measurements."""
import unicodedata
import html
import argparse
from datetime import datetime, timezone
from decimal import Decimal
from html import unescape
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.oscarwylee.com.au"
ROOT = "https://" + HOST + "/"
INDEX = ROOT + "pub/sitemap.xml"
OWNER = "Oscar Wylee Pty Ltd"
MIN_PAGES = 200
NOTE = ("Optical and sunglasses pages identified in the sitemap. Sitemap modification dates do not date prices. "
        "Catalogue coverage, stock, lens options and checkout price unknown.")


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


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], max_bytes=2_000_000, timeout=15)
    if final != url:
        raise ValueError("Unexpected source redirect")
    return body.decode("utf-8")


def directory(xml):
    root = ET.fromstring(xml)
    ns, _, tag = root.tag.rpartition("}")
    if tag != "urlset" or not ns.endswith("/schemas/sitemap/0.9"):
        raise ValueError("Unexpected sitemap type")
    rows, skipped = {}, []
    image = ".//{*}image/{*}"
    pattern = re.compile(re.escape(ROOT) + r"([a-z0-9-]+)\.html")
    for number, item in enumerate(root, 1):
        locs = item.findall(ns + "}loc")
        if item.tag != ns + "}url" or len(locs) != 1 or not locs[0].text:
            skipped.append(dict(entry=number, reason="Incomplete sitemap entry"))
            continue
        url = locs[0].text
        match = pattern.fullmatch(url)
        if not match or match[1] == "faq-sunglasses":
            continue
        handle = match[1]
        titles = {t.text.strip() for t in item.findall(image + "title") if t.text and t.text.strip()}
        title = next(iter(titles)) if len(titles) == 1 else None
        suffix = handle.rpartition("-")[2]
        if "-" in handle and suffix in ("sunglasses", "sunglass", "optical"):
            kind = "optical" if suffix == "optical" else "sunglasses"
        else:
            # Some frame URLs only contain the name. Require explicit catalogue evidence.
            if not title or plain(title) != plain(handle):
                continue
            kinds = {m[1].lower() for c in item.findall(image + "caption")
                     if (m := re.match(re.escape(title) + r" (optical|sunglasses) frame\b", c.text or "", re.I))}
            if len(kinds) != 1:
                continue
            kind = kinds.pop()
        stamp = item.findtext(ns + "}lastmod") or ""
        try:
            updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if updated.tzinfo is None or updated > datetime.now(timezone.utc):
                raise ValueError
        except ValueError:
            skipped.append(dict(entry=number, handle=handle, reason="Invalid page date"))
            continue
        if handle in rows:
            skipped.append(dict(entry=number, handle=handle, reason="Duplicate handle"))
            continue
        rows[handle] = dict(handle=handle, kind=kind, url=url, page_modified=stamp, sitemap_name=title)
    if len(rows) < MIN_PAGES:
        raise ValueError("Unexpectedly short frame index")
    return rows, skipped


def clean(text):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())


def price(page, product, url):
    offer, = product["offers"]
    if offer["@type"] != "Offer" or offer["priceCurrency"] != "AUD" or offer["url"] != url:
        raise ValueError("Unexpected offer or currency")
    amount = str(offer["price"])
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", amount):
        raise ValueError("Invalid price")
    count = page.count('data-price-type="finalPrice"')
    if not count and Decimal(amount) == 0 and "Out of stock" in clean(page):
        return None
    if count != 1 or Decimal(amount) <= 0:
        raise ValueError("No verifiable single product price")
    (field, shown), = re.findall(
        r'data-price-amount="([0-9.]+)"\s+data-price-type="finalPrice"[^>]*>\s*'
        r'<span class="price">\$([0-9]+(?:\.[0-9]{2})?)</span>', page)
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", field) or Decimal(field) != Decimal(shown) or Decimal(amount) != Decimal(shown):
        raise ValueError("Displayed and structured prices disagree")
    return shown


def frame(page, row):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "</html>" not in page or "\ufffd" in page or re.search(r"""\srel\s*=\s*(?:['"](?:[^'"]*\s)?)?next(?=[\s'"/>])""", page, re.I):
        raise ValueError("Incomplete or paged frame")
    objects = [json.loads(d) for d in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
    product, = [d for d in objects if d["@type"] == "Product"]
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    name = clean(title)
    if not name or product["url"] != row["url"] or name != product["name"]:
        raise ValueError("Wrong frame page")
    # Two layouts share the same visible measurement key and order.
    block, = re.findall(r'<div class="frame-(?:table|options)">(.*?)</div>\s*<p class="small-text">(.*?)</p>', page, re.S)
    if "These measurements mean lens width, bridge, and temple length in millimetres (mm)." not in clean(block[1]):
        raise ValueError("Unrecognised measurement units or order")
    dims = re.fullmatch(r"Frame fit (?:Measurements [A-Za-z ]+|[A-Za-z ]+ Measurements) "
                        r"([1-9]\d) - ([1-9]\d?) - ([1-9]\d{2})", clean(block[0]))
    if not dims:
        raise ValueError("Unrecognised frame measurements")
    return dict(row, name=name, lens_width_mm=int(dims[1]), bridge_mm=int(dims[2]),
                temple_length_mm=int(dims[3]), price_aud=price(page, product, row["url"]))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["find", "frame"])
    parser.add_argument("query", help="part of a name for find, exact handle for frame")
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def meta():
        return provenance(url, OWNER, licence="Copyright Oscar Wylee Pty Ltd. All rights reserved.")

    try:
        args = parser.parse_args(argv)
        term = plain(args.query).replace(" ", "-")
        if not re.fullmatch("[a-z0-9][a-z0-9-]{0,100}", term):
            raise Invalid("Enter letters, numbers, spaces and hyphens only")
        index, skipped = directory(fetch(INDEX))
        info = dict(meta(), total=len(index), skipped_count=len(skipped), skipped=skipped)
        if args.command == "find":
            name = plain(term)
            rows = [r for key, r in index.items() if name in plain(key)
                    or (r["sitemap_name"] and name in plain(r["sitemap_name"] + " " + r["kind"]))]
        else:
            # Prefer the literal handle if collapsing dashes would select another page.
            literal = "-".join(args.query.lower().split())
            match = index.get(literal) or index.get(term)
            rows = [match] if match else []
        if not rows:
            if skipped:
                return error_envelope(6, "Could not verify a match in the incomplete sitemap", info)
            raise Invalid("No matching page handles. Catalogue coverage unknown." if args.command == "find"
                          else "Use an exact handle returned by find")
        if args.command == "frame":
            row = rows[0]
            url = row["url"]
            rows = [frame(fetch(url), row)]
            info = dict(meta(), total=1, sitemap=info, latest_data=row["page_modified"],
                        skipped_count=len(skipped), skipped=skipped)
        info.update(returned=len(rows), paging_complete=True, partial=True, note=NOTE)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(),
                              retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, ET.ParseError) as exc:
        return error_envelope(6, f"Could not verify frame data: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{info['returned']} of {info['total']} | {info['note']}")
        if info["skipped_count"]:
            print("Skipped", info["skipped_count"], "sitemap entries", info["skipped"])
        for row in data["results"]:
            print(row["handle"], row["sitemap_name"] or "", row["kind"], row["url"], "modified", row["page_modified"])
            if "name" in row:
                label = "AUD " + row["price_aud"] if row["price_aud"] else "price unknown"
                print(row["name"], label, sep=" | ")
                print("Lens width {lens_width_mm} mm | Bridge {bridge_mm} mm | "
                      "Temple length {temple_length_mm} mm".format(**row))
        if "sitemap" in info:
            print(info["sitemap"]["source_url"], "retrieved", info["sitemap"]["retrieved_at"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
