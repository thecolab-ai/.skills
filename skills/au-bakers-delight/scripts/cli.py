#!/usr/bin/env python3
"""Find Bakers Delight Australia listings and read a product nutrition panel."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Bakers Delight"
HOST = "www.bakersdelight.com.au"
ROOT = "https://" + HOST
INDEX = ROOT + "/sitemap.xml"
PRODUCT = ROOT + "/products/"
SLUG = r"[a-z0-9][a-z0-9-]{0,160}"
NUTRIENTS = {"Energy": "kJ", "Protein": "g", "Fat, Total": "g", "- Saturated": "g",
             "Carbohydrate": "g", "- Sugars": "g", "Dietary Fibre": "g", "Sodium": "mg"}
EXTRA = {"- Trans": "g", "- Polyunsaturated": "g", "- Monounsaturated": "g",
         "- Omega-3 ALA": "mg", "Magnesium": "mg", "Iron": "mg", "Thiamin": "mg"}
WARNING = ("Nutrition panel is undated. Average values may vary with ingredients. "
           "Stock, local prices and allergen suitability unknown.")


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


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, allowed_hosts={HOST}, timeout=16, max_bytes=2000000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower() != requested.netloc.lower()
            or actual.path.rstrip("/") != requested.path.rstrip("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Unexpected redirect. Requested path or parameters changed.")
    return body.decode("utf-8", "replace")


def xml(url, tag):
    raw = fetch(url)
    if "<!DOCTYPE" in raw or "\ufffd" in raw:
        raise ValueError("Unexpected sitemap markup")
    root = ET.fromstring(raw)
    if (not root.tag.endswith("}" + tag) or (tag == "sitemapindex" and not len(root))
            or (root.text or "").strip() or any((entry.tail or "").strip() for entry in root)):
        raise ValueError("Missing sitemap")
    return root


def words(name):
    return re.findall("[a-z0-9]+", plain(name))


def search(query):
    tokens = words(query)
    if tokens[:2] == ["bakers", "delight"]:
        tokens = tokens[2:]
    if not tokens:
        raise Invalid("Enter product words")
    index = xml(INDEX, "sitemapindex")
    link, = [r.findtext("{*}loc") for r in index if "sitemap_products" in r.findtext("{*}loc")]
    if not re.fullmatch(re.escape(ROOT) + r"/sitemap_products_1\.xml\?from=\d+&to=\d+", link):
        raise ValueError("Unexpected product sitemap")
    pages = xml(link, "urlset")
    rows, skipped = [], []
    counts = Counter(entry.findtext("{*}loc", "") for entry in pages)
    verified = 0
    for pos, entry in enumerate(pages, 1):
        if not entry.tag.endswith("}url"):
            raise ValueError("Unexpected product sitemap layout")
        url = entry.findtext("{*}loc", "")
        title = entry.findtext(".//{*}title", "").strip()
        modified = entry.findtext("{*}lastmod", "")
        slug = url.removeprefix(PRODUCT)
        try:
            if len(entry.findall("{*}loc")) != 1:
                raise ValueError("Missing or repeated product URL")
            if url == ROOT + "/":
                continue
            if (not url.startswith(PRODUCT) or not re.fullmatch(SLUG, slug) or counts[url] != 1
                    or not title or datetime.fromisoformat(modified.replace("Z", "+00:00")).tzinfo is None):
                raise ValueError("Changed or duplicate product entry")
        except ValueError as exc:
            name = title or (slug if re.fullmatch(SLUG, slug) else f"Listing {pos}")
            skipped.append(dict(kind="listing", name=name, position=pos, reason=str(exc)))
            continue
        verified += 1
        terms = words(title.replace("&", " and ") + " " + slug)
        if all(any(term in w for w in terms) for term in tokens):
            rows.append(dict(listing=title.strip(), slug=slug, url=url, page_modified=modified))
    if not verified:
        raise ValueError("Product sitemap contains no product URLs for the advertised range")
    if not rows:
        if skipped:
            raise ValueError("Cannot verify a match in an incomplete product sitemap")
        raise Invalid("No matching product listing")
    return link, rows, dict(total=verified + len(skipped), index=INDEX, skipped=skipped, warning=(
        "Sitemap image titles and page modification times only. No panel dates, prices or local availability."))


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def panel(page, url, skipped):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete product page")
    canonical, = re.findall(r'<link\s+rel="canonical"\s+href="([^"]+)"', page)
    title, = re.findall(r'<meta\s+property="og:title"\s+content="([^"]+)"', page)
    name = clean(title).removesuffix(" | Bakers Delight")
    if canonical != url or not name:
        raise ValueError("Product missing or redirected")
    labels = re.findall(r'<span class="nutrition-info__serving-label">(.*?)</span>', page, re.S)
    values = re.findall(r'<span class="nutrition-info__serving-value">(.*?)</span>', page, re.S)
    if labels != ["Serving size:", "Servings per pack:"] or len(values) != 2:
        raise ValueError("Missing nutrition panel or serving basis")
    serving, count = map(clean, values)
    if not re.fullmatch(r"[1-9]\d*(?:\.\d+)?g(?: .+)?", serving) or not re.match(r"[1-9]\d*\b", count):
        raise ValueError("Unrecognised serving size or count")
    table, = re.findall(r'<table class="nutrition-info__table"[^>]*>(.*?)</table>', page, re.S)
    headings = [clean(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)]
    if headings != ["", "Avg qty per serving", "% Daily Intake** per serve", "Avg qty per 100g"]:
        raise ValueError("Changed comparison columns")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(rows) < len(NUTRIENTS) + 1 or table.count("<td") != (len(rows) - 1) * 4:
        raise ValueError("Changed nutrition rows")
    nutrients, extra, omitted, core = [], [], [], []
    cells = [[clean(v) for v in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)] for row in rows[1:]]
    if any(len(row) != 4 for row in cells):
        raise ValueError("Changed nutrition columns")
    counts = Counter(row[0] for row in cells)
    for pos, (nutrient, per_serve, _, per_100g) in enumerate(cells, 1):
        if not nutrient:
            raise ValueError("Missing nutrient label")
        if nutrient in NUTRIENTS:
            core.append(nutrient)
        elif nutrient in EXTRA and counts[nutrient] > 1:
            omitted.append(nutrient)
            skipped.append(dict(kind="nutrient", name=nutrient, position=pos, reason="Repeated nutrient"))
            continue
        unit = NUTRIENTS.get(nutrient, EXTRA.get(nutrient))
        # Keep the source's RDI annotation on optional micronutrients.
        suffix = r"(?: \(\d+(?:\.\d+)?% RDI\*\))?" if nutrient in EXTRA else ""
        if not unit or not all(re.fullmatch(r"<?\s*\d+(?:\.\d+)?\s*" + unit + suffix, val)
                               for val in (per_serve, per_100g)):
            omitted.append(nutrient)
            skipped.append(dict(kind="nutrient", name=nutrient, position=pos,
                                reason="Unknown nutrient" if not unit else "Unverified value or unit"))
            continue
        target = nutrients if nutrient in NUTRIENTS else extra
        target.append(dict(nutrient=nutrient, per_serve=per_serve, per_100g=per_100g))
    if core != list(NUTRIENTS) or not nutrients:
        raise ValueError("Missing, repeated or reordered core nutrient or no verified values")
    return dict(product=name, serving_size=serving, servings_per_pack=count, nutrients=nutrients,
                additional_nutrients=extra, omitted_nutrients=omitted, url=url)


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("search", "nutrition"))
    parser.add_argument("query", help="product words for search, exact slug for nutrition")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if args.action == "search":
            url, rows, extra = search(args.query)
        else:
            if not re.fullmatch(SLUG, args.query):
                raise Invalid("Use the exact product slug from search")
            url = PRODUCT + args.query
            skipped = []
            rows = [panel(fetch(url), url, skipped)]
            extra = dict(total=1, panel_date=None, warning=WARNING, skipped=skipped)
        meta = provenance(url, OWNER, licence="Copyright Bakers Delight Holdings or its licensors")
        meta.update(extra, returned=len(rows), paging_complete=True)
        meta.update(partial=bool(meta["skipped"]), skipped_count=len(meta["skipped"]))
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        if url.startswith(PRODUCT) and exc.status == 404 and not exc.limited:
            return error_envelope(2, "Product page missing. Search for a current slug.", provenance(url, OWNER))
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify listing or panel: {exc}", provenance(url, OWNER))


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print(meta["returned"], "of", meta["total"], meta["warning"])
        if meta["partial"]:
            print("Incomplete results. Skipped", meta["skipped_count"])
            for issue in meta["skipped"]:
                print(issue["kind"], issue["position"], issue["name"], issue["reason"])
        for row in data["results"]:
            if "slug" in row:
                print(row["listing"], row["slug"], row["page_modified"], row["url"], sep=" | ")
            else:
                print(row["product"], "Serving", row["serving_size"], "Servings per pack", row["servings_per_pack"])
                if row["omitted_nutrients"]:
                    print("Other rows omitted:", ", ".join(row["omitted_nutrients"]))
                print("Nutrient | Per serve | Per 100g")
                for n in row["nutrients"] + row["additional_nutrients"]:
                    print(n["nutrient"], n["per_serve"], n["per_100g"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
