#!/usr/bin/env python3
"""Read Decathlon Australia's category previews and product offers."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
from unicodedata import normalize
from urllib.parse import quote, unquote
import xml.etree.ElementTree as ET

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

HOST = "www.decathlon.com.au"
ROOT = "https://" + HOST
INDEX = ROOT + "/c/sitemap_1.xml"
TERMS = "Decathlon website terms. No commercial exploitation rights granted."
CATEGORY = re.compile(r"/c/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.html")
PRODUCT = re.compile(r"/p/[\w-]+\.html")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def product_path(value):
    if not isinstance(value, str) or not value.startswith("/p/"):
        raise ValueError("invalid product path")
    path = normalize("NFC", unquote(value, errors="strict"))
    if not PRODUCT.fullmatch(path):
        raise ValueError("invalid product slug")
    return quote(path)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts=[HOST], max_bytes=5_000_000, timeout=12, same_page=True)


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("missing text field")
    return value.strip()


def money(value):
    if type(value) not in (int, float) or not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", str(value)) or value <= 0:
        raise ValueError("invalid AUD price")
    return format(Decimal(str(value)), ".2f")


def directory(xml):
    root = ET.fromstring(xml)
    ns, _, tag = root.tag.rpartition("}")
    if tag != "urlset" or not ns.endswith("/schemas/sitemap/0.9"):
        raise ValueError("unexpected category sitemap")
    entries, skipped = [], []
    empty_slugs = 0
    latest = datetime.now(timezone.utc) + timedelta(minutes=5)
    for pos, child in enumerate(root, 1):
        try:
            loc, = child.findall(ns + "}loc")
            url = text(loc.text)
            if child.tag != ns + "}url" or list(loc) or not url.startswith(ROOT):
                raise ValueError("unexpected category URL")
            if url == ROOT + "/c/.html":
                empty_slugs += 1
                continue
            path = url.removeprefix(ROOT)
            if not CATEGORY.fullmatch(path):
                raise ValueError("unexpected category path")
            stamps = child.findall(ns + "}lastmod")
            stamp = (stamps[0].text or "").strip() if len(stamps) == 1 and not list(stamps[0]) else None
            if stamp:
                date = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
                if date > latest:
                    raise ValueError("future timestamp")
            entries.append((pos, dict(path=path, url=url, lastmod=stamp or None)))
        except ValueError:
            skipped.append(dict(position=pos, reason="Invalid category URL or timestamp"))
    counts = Counter(row["path"] for _, row in entries)
    rows = []
    for pos, row in entries:
        if counts[row["path"]] == 1:
            rows.append(row)
        else:
            skipped.append(dict(position=pos, reason="Duplicate category path"))
    if not rows:
        raise ValueError("no verifiable sitemap paths")
    unknown = sum(r["lastmod"] is None for r in rows)
    return rows, dict(skipped=skipped, skipped_count=len(skipped), unknown_lastmod=unknown,
                      empty_slugs=empty_slugs, partial=bool(unknown or skipped))


def page(body, url):
    scripts = re.findall(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', body, re.S)
    if len(scripts) != 1 or "</html>" not in body:
        raise ValueError("incomplete page")
    data = json.loads(scripts[0])["props"]["pageProps"]
    canonical = data["seoMetaInfo"]["canonicalHref"]
    if url.startswith(ROOT + "/p/") and isinstance(canonical, str) and canonical.startswith(ROOT + "/p/"):
        canonical = ROOT + product_path(canonical[len(ROOT):])
    if canonical != url:
        raise ValueError("different page returned")
    return data


def preview(data, path):
    category = data["category"]
    if "/c" + category["url"] != path:
        raise ValueError("category mismatch")
    products = data["seoProducts"]
    if not isinstance(products, list):
        raise ValueError("no products in preview")
    counts = dict(seoProductCount=data["seoProductCount"], numberOfProducts=category["numberOfProducts"])
    if (any(type(n) is not int or n < 0 for n in counts.values())
            or counts["seoProductCount"] < len(products) or (not products and any(counts.values()))):
        raise ValueError("inconsistent preview count")
    entries, skipped = [], []
    for pos, item in enumerate(products, 1):
        try:
            target = product_path(item["url"])
            if item["currency"] != "AUD":
                raise ValueError("unexpected currency")
            entries.append((pos, dict(name=text(item["name"]), preview_aud=money(item["price"]), url=ROOT + target)))
        except (ValueError, KeyError, TypeError):
            skipped.append(dict(position=pos, reason="Invalid preview link, name or AUD price"))
    occurrences = Counter(row["url"] for _, row in entries)
    rows = []
    for pos, row in entries:
        if occurrences[row["url"]] != 1:
            skipped.append(dict(position=pos, reason="Duplicate product link"))
        else:
            rows.append(row)
    if products and not rows:
        raise ValueError("no verifiable preview rows")
    return rows, dict(category=text(category["name"]), reported_counts=counts, partial=bool(products),
                      skipped=skipped, skipped_count=len(skipped))


def offers(data, path):
    product = data["product"]
    model = text(product["modelId"])
    if (model != data["modelId"] or product_path(product["url"]) != path
            or not path.endswith("-" + model + ".html") or product["price"]["currency"] != "AUD"):
        raise ValueError("model or currency mismatch")
    listed = money(product["price"]["value"])
    items = product["items"]
    if not isinstance(items, list):
        raise ValueError("invalid options list")
    counts = Counter(i["itemId"].strip() for i in items if isinstance(i, dict) and isinstance(i.get("itemId"), str))
    rows, skipped = [], []
    for pos, item in enumerate(items, 1):
        try:
            key = text(item["itemId"])
            if (counts[key] != 1 or item["modelId"] != model or product_path(item["url"]) != path
                    or item["currency"] != "AUD" or item["partnerName"] != product["partnerName"]
                    or type(item["desactivated"]) is not bool):
                raise ValueError("inconsistent product option")
            ean = item.get("ean")
            if not isinstance(ean, str) or not re.fullmatch(r"[0-9]{8}|[0-9]{12,14}", ean):
                ean = None
            rows.append(dict(size=text(item["size"]), seller=text(item["partnerName"]),
                             item_id=key, ean=ean, price_aud=money(item["currentPrice"]),
                             deactivated=item["desactivated"]))
        except (ValueError, KeyError, TypeError):
            skipped.append(dict(position=pos, reason="Invalid or repeated product option"))
    if listed not in {r["price_aud"] for r in rows}:
        raise ValueError("no option matches displayed model price")
    info = dict(model_id=model, name=text(product["name"]), brand=text(product["brand"]["name"]),
                model_price_aud=listed, partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
    return rows, info


def lookup(argv):
    parser = Parser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    for name in ("categories", "category", "product"):
        sub = subs.add_parser(name, allow_abbrev=False)
        sub.add_argument("query" if name == "categories" else "url")
        if name == "category":
            sub.add_argument("--query", help="substring of product name in this preview")
        sub.add_argument("--json", action="store_true")
    url = ROOT + "/"

    def meta():
        return provenance(url, "Decathlon Australia", licence=TERMS)

    try:
        args = parser.parse_args(argv)
        term = getattr(args, "query", None)
        if term is not None and (not plain(term) or len(term.strip()) > 100):
            raise Invalid("enter a search phrase of 1–100 characters")
        if args.command == "categories":
            url = INDEX
            rows, extra = directory(fetch(url))
            info = dict(meta(), **extra, scope="Category paths in sitemap 1 only. Lastmod is a sitemap timestamp.")
        else:
            path = args.url.removeprefix(ROOT)
            if args.command == "product":
                try:
                    path = product_path(path)
                except ValueError:
                    raise Invalid("use a clean Decathlon Australia product URL or path")
            elif not CATEGORY.fullmatch(path):
                raise Invalid("use a clean Decathlon Australia page URL or path without parameters")
            url = ROOT + path
            body = fetch(url)
            data = page(body, url)
            if args.command == "category":
                rows, extra = preview(data, path)
                if not rows:
                    empty_page.check(body)
                scope = ("Partial category preview. Site counts can differ. Preview prices are undated. "
                         "Check product for options. Stock unknown.")
            else:
                rows, extra = offers(data, path)
                scope = ("Listed items for this model only. Prices undated. Validity and stock unknown. "
                         "Deactivated items may still have prices.")
            info = dict(meta(), scope=scope, **extra)
        info["checked"] = len(rows) + info.get("skipped_count", 0)
        if term is not None:
            query = term.strip().casefold() if args.command == "categories" else plain(term)
            if args.command == "categories":
                rows = [r for r in rows if query.replace(" ", "-") in r["path"].casefold()]
            else:
                rows = [r for r in rows if query in plain(r["name"])]
            if not rows and (info["checked"] or args.command != "category"):
                if info.get("skipped_count"):
                    return error_envelope(6, "No verified match in incomplete listing", info)
                raise Invalid("No matching rows in this sitemap or category preview.")
        complete = args.command == "product" or (args.command == "category" and info["checked"] == 0)
        if complete and args.command == "category":
            info["scope"] = "Source reports no products in this category. Stock unknown."
        info.update(returned=len(rows), total=info["checked"] if complete else None,
                    paging_complete=complete and not info["skipped_count"])
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, ET.ParseError, OverflowError) as exc:
        return error_envelope(6, f"Unexpected Decathlon data ({exc})", meta())


def main(argv):
    result = lookup(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print(f"{info['returned']} of {info['checked']} checked. {info['scope']}")
        if "category" in info:
            print(info["category"], info["reported_counts"])
        if info.get("unknown_lastmod"):
            print("Partial. Unknown sitemap timestamps", info["unknown_lastmod"])
        if info.get("skipped_count"):
            print("Partial. Skipped", info["skipped_count"], info["skipped"])
        if "model_id" in info:
            print(info["brand"], info["name"], info["model_id"], "AUD", info["model_price_aud"])
        for row in result["results"]:
            if "lastmod" in row:
                print(row["lastmod"] or "Unknown update", row["url"])
            elif "preview_aud" in row:
                print(row["name"], "AUD", row["preview_aud"], row["url"])
            else:
                flag = "DEACTIVATED" if row["deactivated"] else ""
                print(row["size"], row["seller"], "AUD", row["price_aud"],
                      "item", row["item_id"], "EAN", row["ean"] or "unknown", flag)
        print(TERMS)
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
