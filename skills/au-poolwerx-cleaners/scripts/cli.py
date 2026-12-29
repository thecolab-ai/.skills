#!/usr/bin/env python3
"""Read Poolwerx Australia's public pool cleaner specifications."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.poolwerx.com.au"
BASE = "https://" + HOST
CATEGORIES = {"robotic": "robotic-pool-cleaners", "cordless": "cordless-robotic-cleaners"}
NOTE = ("Published specifications only. Revision unknown. Keep original units and qualifications. "
        "Unlisted features unknown. No stock, suitability or warranty eligibility check.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
    if final.removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected source redirect")
    return body.decode("utf-8")


def fetch(url):
    p = fetch_text(url)
    require(f'rel="canonical" href="{url}"' in p and "</html>" in p and "\ufffd" not in p,
            "Incomplete page or wrong product")
    return p


def catalogue(p, category):
    p = re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", p, flags=re.S | re.I)
    block, = re.findall(r'"filter\(\{configData: ([^"]+)"', p)
    data, end = json.JSONDecoder().raw_decode(html.unescape(block))
    require(html.unescape(block)[end:].strip() == "})" and data["currentCategory"] == category
            and type(data["currentPage"]) is int and data["currentPage"] == 1, "Unexpected category")
    items, total, pages = data["products_list"], data["totalProducts"], data["totalPages"]
    require(isinstance(items, list) and type(total) is int and type(pages) is int
            and (0 < len(items) <= total and 1 <= pages <= total and (pages == 1) == (len(items) == total)
                 or not items and total == 0 and pages in (0, 1)), "Invalid Poolwerx listing")
    rows, skipped = [], []
    counts = Counter(item["defaultConcreteSku"].casefold() for item in items
                     if isinstance(item, dict) and isinstance(item.get("defaultConcreteSku"), str))
    for i, item in enumerate(items, 1):
        try:
            name, brand, sku = item["abstractName"], item["brandName"], item["defaultConcreteSku"]
            path = item["url"] + "/"
            require(all(isinstance(x, str) and x.strip() for x in (sku, name, brand))
                    and re.fullmatch(r"[a-zA-Z0-9-]+", sku) and counts[sku.casefold()] == 1
                    and re.fullmatch(r"/shop/" + category + r"/[a-z0-9-]+/" + sku + "/", path)
                    and f'href="{path}"' in p, "Invalid item")
            rows.append(dict(name=name, brand=brand, sku=sku, url=BASE + path))
        except (KeyError, TypeError, ValueError):
            label = ""
            if isinstance(item, dict):
                label = " ".join(str(item[k]) for k in ("defaultConcreteSku", "abstractName")
                                 if isinstance(item.get(k), str))
            skipped.append(f"item {i} {label}".strip())
    has_next = re.search(r"""<[^>]*\srel\s*=\s*['"]?next\b""", p, re.I)
    if not total:
        require(not has_next and not any(k in data for k in ("error", "errors", "next", "nextPage"))
                and not re.search(r"/shop/" + category + r"/[\w-]+/|[?&]page=(?:[2-9]|1[0-9])|unable to load|"
                                  r"failed to load|temporarily unavailable|access denied|verify you are human", p, re.I),
                "Conflicting empty Poolwerx category")
    return rows, dict(total=total, skipped=skipped, skipped_count=len(skipped), omitted=total - len(rows),
                      paging_finished=pages <= 1 and len(items) == total and not has_next)


def unique_fields(pairs):
    require(len(pairs) == len(dict(pairs)), "Repeated specification key")
    return dict(pairs)


def key_features(page):
    blocks = re.findall(r'x-data="\{ serverOverview: ([^"]+) \}"', page)
    if len(blocks) != 1:
        return []
    try:
        overview = json.loads(html.unescape(blocks[0]))
    except ValueError:
        return []
    if not isinstance(overview, str):
        return []
    sections = re.findall(r"<h3>Key Features(?: and Benefits)?:?</h3>\s*(?:<p></p>\s*)?"
                          r"<ul>(.*?)</ul>", overview, re.S | re.I)
    if len(sections) != 1:
        return []
    bullets = re.findall(r"<li>(.*?)</li>", sections[0], re.S)
    return [text for bullet in bullets
            if (text := " ".join(html.unescape(re.sub("<[^>]+>", " ", bullet)).split()))]


def specifications(p, item):
    sku, = re.findall(r'current_product_concrete_sku_value">\s*([^<]+)</span>', p)
    title, = re.findall(r'<h1\b[^>]*>([^<]+)</h1>', p)
    require(sku.strip() == item["sku"] and html.unescape(title).strip() == item["name"],
            "Product name or SKU mismatch")
    block, = re.findall(r'x-data="\{ serverSpecifications: ([^"]+) \}"', p)
    specs = json.loads(html.unescape(block), object_pairs_hook=unique_fields)
    require(isinstance(specs, dict) and specs, "No specification table")
    values, missing = {}, []
    for key, value in specs.items():
        if isinstance(value, str) and key.strip() and value.strip() and value.strip() not in ("-", "—"):
            values[key] = value
        else:
            missing.append(key or "unnamed field")
    require(values, "No readable specifications")
    return dict(item, specifications=values, missing_fields=missing, key_features=key_features(p))


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", choices=CATEGORIES)
    parser.add_argument("sku", nargs="?", help="SKU or exact model name from this category")
    parser.add_argument("--json", action="store_true")
    url, retry = BASE + "/shop/", None
    coverage = {}

    def metadata():
        return provenance(url, "Poolwerx Australia", licence="© Poolwerx Corporation Pty. Ltd.")

    try:
        args = parser.parse_args(argv)
        category = CATEGORIES[args.category]
        url += category + "/"
        listing = url
        rows, info = catalogue(fetch(url), category)
        complete = info["paging_finished"] and not info["skipped"]
        coverage = dict(info, category_url=listing, complete=False, returned=0)
        require(rows or info["total"] == 0, "No verified cleaner listings. SKU matches unknown.")
        query = plain(args.sku)
        if args.sku is not None and not query:
            raise InputError("Supply a SKU or model name")
        if rows and args.sku is not None:
            matches = [r for r in rows if r["sku"].casefold() == args.sku.strip().casefold()]
            if not matches:
                matches = [r for r in rows if plain(r["sku"]) == query]
            require(len(matches) <= 1, "Ambiguous SKU in category.")
            if not matches:
                matches = [r for r in rows if query in (plain(r["name"]), plain(r["brand"] + " " + r["name"]))]
                if len(matches) > 1:
                    raise InputError("Ambiguous model name. Use a listed SKU.")
                if matches:
                    require(complete, "Incomplete category. Use a listed SKU to identify the model.")
            if not matches:
                require(complete, f"Incomplete category. SKU match unknown. {info['omitted']} of "
                                  f"{info['total']} omitted. Paging finished: {info['paging_finished']}.")
                coverage = {}
                raise InputError("No matching SKU or model on the first category page. List the category first.")
            match = matches[0]
            url = match["url"]
            rows = [specifications(fetch(url), match)]
            complete = complete and not rows[0]["missing_fields"]
        note = NOTE
        if not rows:
            note = "No cleaners listed in this category. Availability and specifications unknown."
        elif rows[0].get("key_features"):
            note += " Key Features are separate seller claims and can disagree with the table. Preserve both."
        doc = result_envelope(rows, dict(metadata(), **info, category_url=listing, latest_data=None,
                                         returned=len(rows), complete=complete, note=note))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code, message = (4 if isinstance(exc, nzfetch.Blocked) else 5), f"network error: {exc}"
        retry = exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify Poolwerx listing or specifications: {exc}"
    if code:
        doc = error_envelope(code, message, dict(metadata(), **coverage), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
        if coverage.get("skipped"):
            print("Skipped", coverage["skipped_count"], *coverage["skipped"], sep=" | ", file=sys.stderr)
    else:
        print(url, doc["meta"]["retrieved_at"], doc["meta"]["note"])
        print(f"{len(rows)} returned from {info['total']} category listings. Paging finished: {info['paging_finished']}")
        if not complete:
            print("Partial. Omitted from category:", info["omitted"], "Skipped:", info["skipped_count"], *info["skipped"])
        for r in rows:
            print(r["sku"], r["brand"], r["name"], r["url"])
            for key, value in r.get("specifications", {}).items():
                print(" ", key, "|", value)
            for feature in r.get("key_features", []):
                print("  Key Features |", feature)
            if r.get("missing_fields"):
                print("Unknown:", *r["missing_fields"])
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
