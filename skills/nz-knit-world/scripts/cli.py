#!/usr/bin/env python3
"""Find Knit World NZ-made collection products by title or shade."""
import unicodedata
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "knitting.co.nz"
BASE = "https://" + HOST + "/"
COLLECTION = BASE + "collections/yarns-new-zealand-made"
LIMIT = 50
FEED = COLLECTION + f"/products.json?limit={LIMIT}"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def yarn_text(text):
    return re.sub(r"(?<=\d) ply\b", "ply", plain(text))


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch_text(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if final.removesuffix("/") != url:
        raise ValueError("Unexpected destination for requested page")
    return raw.decode("utf-8")


def fetch_json(url, **options):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=True, accept="application/json,*/*", **options)
    if final != url:
        raise ValueError("Unexpected destination for requested feed")
    return json.loads(raw.decode("utf-8"))


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def yarn_details(body):
    body = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", body, flags=re.I | re.S)
    lines = [clean(part) for part in re.split(r"<br[^>]*>|</p>|</?li\b[^>]*>", body, flags=re.I)]

    def unique(pattern):
        found = [line for line in lines if re.match(pattern, line, re.I)]
        return found[0] if len(found) == 1 and len(found[0]) < 110 else None

    # "Weight: 8ply" is a yarn class. Only use explicit mass or per-ball wording.
    size = unique(r"Ball Size:\s*\d")
    weight = unique(r"(?:Ball )?Weight:\s*\d+(?:\.\d+)?\s*g\b")
    length = unique(r"(?:Length|Meterage):\s*.*\d\s*m\b")
    if length and re.search(r"\bper\s+\d+\s*g\b", length, re.I):
        size = size or length
    fibre = unique(r"(?:Fibre(?: Content)?|Blend):\s*\S")
    # Older descriptions open with three short lines, including kits sold by the hank.
    if (not any((size, weight, length, fibre)) and len(lines) >= 3
            and re.fullmatch(r"\d+% [\w% ,.-]{2,90}", lines[0])
            and re.fullmatch(r"Approx\.? \d+m", lines[1], re.I)
            and re.fullmatch(r"\d+g(?: hank)?", lines[2], re.I)):
        fibre, length, size = lines[:3]
    return dict(ball_size_label=size or weight, length_label=length, fibre_label=fibre)


def collection_count(page):
    if 'Shopify.currency = {"active":"NZD"' not in page or "</html>" not in page:
        raise ValueError("unverified collection or currency")
    visible = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    heading, = re.findall(r"<h1\b[^>]*>.*?</h1>", visible, re.I | re.S)
    if (clean(heading) != "Yarns - New Zealand Made"
            or re.search(r"""<[^>]*(?:\shidden\b|aria-hidden\s*=\s*['"]?true\b|display\s*:\s*none|visibility\s*:\s*hidden)""",
                         heading, re.I)):
        raise ValueError("wrong collection heading")
    counts = re.findall(r"Showing (\d+) - (\d+) of (\d+) products", clean(visible))
    if 'class="empty-state__description"' in visible:
        notices = re.findall(r'<p class="empty-state__description">([^<]+)</p>', visible)
        if (counts or notices != ["Your criteria did not match any products."]
                or re.findall(r'<p class="collection__products-count [^"]*">([^<]+)</p>', visible)
                != ["0 products", "No products"]
                or re.findall(r'<span class="collection__mobile-active-filters-results">([^<]+)</span>', visible)
                != ["0 results"]
                or re.search(r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b|[?&]page=|/products/|product-item__|unable to load|unavailable""",
                             visible, re.I)):
            raise ValueError("unverified empty collection")
        return 0
    totals = {total for first, last, total in counts if first == "1" and 0 < int(last) <= int(total)}
    if len(totals) != len({total for _, _, total in counts}):
        raise ValueError("conflicting collection counts")
    if len(totals) != 1 or not 0 < int(next(iter(totals))) < LIMIT:
        raise ValueError("missing, conflicting or paginated feed total")
    return int(totals.pop())


def product_options(product):
    option, = product["options"]
    if (option["name"] not in ("Colour", "Color", "Title")
            or (option["name"] == "Title" and option["values"] != ["Default Title"])):
        raise ValueError("changed shade options")
    return option["values"], option["name"]


def variant(v, pid, handle, title, values, details, variant_ids):
    option_name, labels = details
    vid, price, label = v["id"], v["price"], v["title"]
    updated = datetime.fromisoformat(v["updated_at"].replace("Z", "+00:00"))
    if (type(vid) is not int or vid <= 0 or variant_ids[vid] != 1 or v["product_id"] != pid
            or label not in values or label != v["option1"] or type(v["available"]) is not bool
            or not re.fullmatch(r"[0-9]+\.[0-9]{2}", price) or price == "0.00"
            or updated.utcoffset() is None or updated > datetime.now(timezone.utc)):
        raise ValueError("invalid variant, price, time or availability")
    shade = label.strip() if option_name != "Title" else None
    return dict(title=title, shade=shade, **labels, price_nzd=price,
                listed_available=v["available"], variant_updated_at=v["updated_at"],
                url=BASE + "products/" + handle + "?variant=" + str(vid))


def parse(data, expected, skipped=None):
    products = data["products"]
    if not isinstance(products, list) or set(data) != {"products"} or len(products) != expected:
        raise ValueError("collection and feed counts differ")
    if skipped is None:
        skipped = []
    # A repeated ID cannot identify a unique product or variant URL.
    ids = Counter(p["id"] for p in products if isinstance(p, dict) and type(p.get("id")) is int)
    handles = Counter(p["handle"] for p in products if isinstance(p, dict) and isinstance(p.get("handle"), str))
    variant_ids = Counter(v["id"] for p in products if isinstance(p, dict) and isinstance(p.get("variants"), list)
                          for v in p["variants"] if isinstance(v, dict) and type(v.get("id")) is int)
    rows = []
    for position, product in enumerate(products, 1):
        title = f"product {position}"
        try:
            if not product["title"].strip():
                raise ValueError("missing title")
            title = product["title"].strip()
            pid, handle, choices = product["id"], product["handle"], product["variants"]
            values, option = product_options(product)
            if (type(pid) is not int or pid <= 0 or ids[pid] != 1
                    or not re.fullmatch("[a-z0-9-]+", handle) or handles[handle] != 1
                    or not isinstance(choices, list) or not 0 < len(choices) < 100
                    or not isinstance(values, list) or not values or not all(v.strip() for v in values)
                    or len(values) != len(set(values))):
                raise ValueError("invalid product or options")
            body = product.get("body_html")
            details = option, yarn_details(body if isinstance(body, str) else "")
        except (ValueError, KeyError, TypeError, AttributeError):
            skipped.append(title)
            continue
        # Competing prices for one option have no trustworthy first row.
        listed = Counter(v["title"] for v in choices
                         if isinstance(v, dict) and isinstance(v.get("title"), str))
        for number, v in enumerate(choices, 1):
            name = v.get("title") if isinstance(v, dict) else None
            try:
                if not isinstance(name, str) or listed[name] != 1:
                    raise ValueError("invalid or duplicate option")
                row = variant(v, pid, handle, title, values, details, variant_ids)
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                label = name if isinstance(name, str) and name else f"variant {number}"
                skipped.append(f"{title} / {label}")
                continue
            rows.append(row)
        if len(choices) < len(values):
            missing = [v for v in values if v not in listed]
            if len(missing) == len(values) - len(choices):
                skipped.extend(f"{title} / {v} (missing)" for v in missing)
            else:
                skipped.append(f"{title} (incomplete option list)")
    if expected and not rows:
        raise ValueError("No verifiable variants: " + ", ".join(skipped))
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--yarn", help="product title substring")
    parser.add_argument("--shade", help="shade label or code substring")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(FEED, "Knit World NZ", licence="Copyright Knit World NZ. No open licence identified.")

    try:
        args = parser.parse_args(argv)
        if ((args.yarn is None and args.shade is None)
                or any(v is not None and not plain(v) for v in (args.yarn, args.shade))):
            raise InputError("Provide non-empty --yarn or --shade text")
        literal, yarn, shade = plain(args.yarn), yarn_text(args.yarn), plain(args.shade)
        options = dict(allowed_hosts=[HOST], timeout=15, max_bytes=1_500_000)
        count = collection_count(fetch_text(COLLECTION, **options))
        skipped = []
        rows = parse(fetch_json(FEED, **options), count, skipped)
        matches = [r for r in rows if (literal in plain(r["title"]) or yarn in yarn_text(r["title"]))
                   and shade in plain(r["shade"])]
        info = dict(meta(), collection_url=COLLECTION, products=count, variants=len(rows),
                    returned=len(matches), paging_complete=not skipped, price_date=None,
                    skipped_count=len(skipped), skipped=skipped, partial=bool(skipped),
                    note="Collection only. Online listing flag, no store quantities, dye lot or confirmed restock. "
                         "Unlabelled ball size unknown. Variant timestamp is not a price date.")
        if not rows:
            info["note"] = "No yarns listed. Availability unknown. " + info["note"]
        if skipped and not matches:
            return error_envelope(6, "Incomplete collection. Skipped: " + ", ".join(skipped), info)
        if rows and not matches:
            raise InputError("No matching yarn or shade in New Zealand Made collection")
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Knit World collection ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(info["returned"], "of", info["variants"], "variants in", info["products"], "products.", info["note"])
        if info["skipped"]:
            print("Partial. Skipped", info["skipped_count"], *info["skipped"])
        for row in data["results"]:
            print(row["title"], "•", row["shade"] or "No shade label", "• NZD", row["price_nzd"],
                  "• listed available", row["listed_available"])
            print(" ", row["ball_size_label"] or "Ball size unknown", "• updated", row["variant_updated_at"])
            if row["length_label"] and row["length_label"] != row["ball_size_label"]:
                print(" ", row["length_label"])
            if row["fibre_label"]:
                print(" ", row["fibre_label"])
            print(" ", row["url"])
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
