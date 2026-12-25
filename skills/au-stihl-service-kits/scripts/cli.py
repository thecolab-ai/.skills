#!/usr/bin/env python3
"""Read numbered STIHL Australia service kit links or one published part and price."""
import argparse
from collections import Counter
from datetime import date, datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

HOST = "www.stihl.com.au"
ROOT = f"https://{HOST}"
INDEX = ROOT + "/sitemap.xml"
PREFIX = ROOT + "/en/ap/service-kit-"
SITEMAP_NAMESPACE = "www.sitemaps.org/schemas/sitemap/0.9"
NOTE = ("Numbered product links only. Sitemap dates are not price dates. Structured prices may change. "
        "Check model and machine-number notes on the product page. Fit, stock and dealer pricing unknown.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=2000000, same_page=True)


def directory(source):
    root = ET.fromstring(source)
    ns, _, tag = root.tag.partition("}")
    require(ns.removeprefix("{http://") == SITEMAP_NAMESPACE and tag == "urlset" and len(root),
            "Changed sitemap or index")
    ns += "}"
    candidates, skipped = [], []
    today = datetime.now(timezone.utc).date()
    for pos, entry in enumerate(root, 1):
        links = entry.findall(ns + "loc")
        if entry.tag != ns + "url" or len(links) != 1 or not links[0].text:
            skipped.append(pos)
            continue
        url = links[0].text
        if not url.startswith(ROOT + "/"):
            skipped.append(pos)
            continue
        if not url.startswith(PREFIX):
            continue
        match = re.fullmatch(r"([1-9][0-9]*)(?:%3A)?-[a-z0-9-]+", url[len(PREFIX):])
        if not match:
            skipped.append(pos)
            continue
        try:
            modified = date.fromisoformat(entry.findtext(ns + "lastmod") or "")
            modified = modified.isoformat() if modified <= today else None
        except ValueError:
            modified = None
        candidates.append((pos, dict(kit=match[1], url=url, sitemap_modified=modified)))
    counts = Counter(item["kit"] for _, item in candidates)
    rows = []
    for pos, item in candidates:
        if counts[item["kit"]] > 1:
            skipped.append(pos)
        else:
            rows.append(item)
    require(rows, "No verified service kit links")
    return sorted(rows, key=lambda row: int(row["kit"])), sorted(skipped)


def machine_notes(description):
    require(isinstance(description, str) and description.strip() and "\ufffd" not in description,
            "Missing description")
    notes = []
    for block in re.split(r"</(?:p|li)>", description):
        text = " ".join(html.unescape(re.sub(r"</?[a-zA-Z][^<>]*>", " ", block)).split())
        if re.search(r"machine number|serial number|\b[0-9]{7,}\b", text, re.I):
            require(not re.search(r"<(?:del|strike|s)\b|line-through", block, re.I),
                    "Changed machine number text")
            notes.append(text)
    return notes or None


def product(page, link):
    require("</html>" in page and page.count(f'<link rel="canonical" href="{link["url"]}"') == 1,
            "Different or incomplete product page")
    schemas = [empty_page.no_error(json.loads(body)) for body in re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
    item, = [s for s in schemas if isinstance(s, dict) and s.get("@type") == "Product"]
    model, = item["model"]
    offer, aggregate = model["offers"], item["offers"]
    require(item["@id"] == link["url"] == offer["url"] and model["@type"] == "ProductModel"
            and item["brand"] == model["brand"] == "STIHL", "Wrong product")
    for title in (item["name"], model["name"]):
        require(re.match(r"Service Kit " + link["kit"] + r"\b", title) and "\ufffd" not in title, "Kit mismatch")
    sku = model["sku"]
    require(re.fullmatch(r"[A-Z0-9]{11}", sku) and
            re.findall(r"Part No\.<!-- --> <!-- -->([^<]+)</span>", page) == [sku], "Part number mismatch")
    amount = offer["price"]
    require(offer["@type"] == "Offer" and aggregate["@type"] == "AggregateOffer" and
            aggregate["offerCount"] == "1" and aggregate["priceCurrency"] == offer["priceCurrency"] == "AUD"
            and re.fullmatch(r"[0-9]+\.[0-9]{2}", amount)
            and amount == aggregate["lowPrice"] == aggregate["highPrice"], "Inconsistent offer")
    (displayed, star), = re.findall(r'<div class="invisible"><span class=" price-value">\$([0-9.]+)'
                                 r'(<span data-test-id="price-asterisk">\*</span>)?</span></div>'
                                 r'<div class="m_infobox-price__tax-info">All prices include 10% GST\.</div>', page)
    require(displayed == amount and page.count('class="m_infobox-price__tax-info"') == 1, "Changed price or GST")
    require(item["description"] == model["description"], "Conflicting kit descriptions")
    return dict(link, part_number=sku, title=item["name"], model_title=model["name"],
                price_aud=amount, price_marker="*" if star else None, gst="includes 10% GST",
                machine_number_notes=machine_notes(item["description"]))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kit", nargs="?", help="Exact kit number from the index")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if args.kit is not None and not re.fullmatch("[1-9][0-9]*", args.kit):
            raise Invalid("Use the numeric service kit number")
        rows, skipped = directory(fetch(INDEX))
        count = len(rows)
        if args.kit:
            matches = [r for r in rows if r["kit"] == args.kit]
            if not matches:
                require(not skipped, "No verified match in incomplete index")
                raise Invalid("No matching numbered service kit in this sitemap")
            url = matches[0]["url"]
            rows = [product(fetch(url), matches[0])]
        meta = provenance(url, "STIHL Australia", licence="© STIHL. All rights reserved.")
        meta.update(sitemap=INDEX, latest_data=None, verified_links=count, returned=len(rows), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped_sitemap_positions=skipped, note=NOTE)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, "STIHL Australia"), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, ET.ParseError, RecursionError) as exc:
        code, message = 6, f"Could not verify STIHL catalogue: {exc}"
    return error_envelope(code, message, provenance(url, "STIHL Australia"))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(m["source_url"], doc["error"]["message"], file=sys.stderr)
    else:
        print("STIHL Australia", m["source_url"], m["retrieved_at"], NOTE)
        print(m["returned"], "of", m["verified_links"], "verified sitemap links, one index")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], "sitemap positions", m["skipped_sitemap_positions"])
        for row in doc["results"]:
            print("Kit", row["kit"], row["url"], "sitemap modified", row["sitemap_modified"] or "unknown")
            if "part_number" in row:
                print(row["title"], "part", row["part_number"], "AUD", row["price_aud"] + (row["price_marker"] or ""),
                      row["gst"])
                if row["model_title"] != row["title"]:
                    print("Model title", row["model_title"])
                print("Machine-number notes", " | ".join(row["machine_number_notes"] or ["unknown"]))
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
