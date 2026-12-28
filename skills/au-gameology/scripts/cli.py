#!/usr/bin/env python3
"""Read Australian Gameology suggestions and a single board game's published labels."""
import argparse
from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.gameology.com.au"
BASE = "https://" + HOST
LIMIT = 5
TERMS = "Gameology terms of use. Personal use only."
HANDLE = re.compile(r"[a-z0-9][a-z0-9_-]{0,199}")
SPEC = ["Release Date", "Time To Play", "Number of Players", "Vendor", "Ages"]
NOTE = ("Storefront labels only. Purchase button does not establish stock or delivery. Release dates can change. "
        "Unlabelled play times have unknown units. Blank fields are unknown. Product date unknown. Feed timestamps can reflect request time.")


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


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != requested.scheme or actual.netloc.lower().removesuffix(":443") != requested.netloc
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(requested.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested page or search parameters")
    return body.decode("utf-8")


def unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return record


def fetch_json(url, **options):
    text = fetch_text(url, accept="application/json,*/*", expect_json=True, **options)
    return json.loads(text, object_pairs_hook=unique_fields)


def required(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Missing or unreadable game field")
    return value


def suggestion_prices(item):
    low, high = item.get("price_min"), item.get("price_max")
    if (all(isinstance(v, str) and re.fullmatch(r"[0-9]{1,8}\.[0-9]{2}", v) for v in (low, high))
            and 0 < int(low.replace(".", "")) <= int(high.replace(".", ""))):
        return {"price_min": low, "price_max": high}
    return {}


def suggestions(data):
    if any(key in level for level in (data, data["resources"], data["resources"]["results"])
           for key in ("error", "errors")):
        raise ValueError("Suggestion service error")
    items = data["resources"]["results"]["products"]
    if items == []:
        if data != {"resources": {"results": {"products": []}}}:
            raise ValueError("Unverified empty suggestions")
        return [], []
    if not isinstance(items, list) or not 1 <= len(items) <= LIMIT:
        raise ValueError("Unexpected suggestion count")
    rows, skipped, seen = [], [], set()
    for index, item in enumerate(items, 1):
        name = f"suggestion {index}"
        try:
            handle = required(item["handle"])
            if not HANDLE.fullmatch(handle):
                raise ValueError("Invalid handle")
            name = handle
            path = "/products/" + handle
            if handle in seen or ("url" in item and required(item["url"]).split("?")[0] != path):
                raise ValueError("Duplicate or mismatched suggestion")
            row = dict(title=required(item["title"]), category=required(item["type"]),
                       handle=handle, url=BASE + path, **suggestion_prices(item))
        except (ValueError, KeyError, TypeError):
            skipped.append(name)
            continue
        rows.append(row)
        seen.add(handle)
    if skipped and not rows:
        raise ValueError("No verifiable suggestions. Skipped " + ", ".join(skipped))
    return rows, skipped


def edition(data, handle, now):
    if "error" in data or "errors" in data:
        raise ValueError("Product service error")
    p = data["product"]
    if p["handle"] != handle or not isinstance(p["variants"], list) or not p["variants"]:
        raise ValueError("Product mismatch or no variants")
    if required(p["product_type"]) != "Board Games" or len(p["variants"]) != 1:
        raise Invalid("Only single-variant Board Games listings are supported")
    v = p["variants"][0]
    if v["price_currency"] != "AUD" or not re.fullmatch(r"[1-9][0-9]*\.[0-9]{2}", required(v["price"])):
        raise ValueError("Unexpected price or currency")
    stamp = required(p["updated_at"])
    updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if updated.tzinfo is None or updated > now + timedelta(minutes=5):
        raise ValueError("Unknown offset, future product feed")
    row = dict(title=required(p["title"]), price_aud=v["price"])
    if isinstance(v.get("sku"), str) and v["sku"].strip():
        row["sku"] = v["sku"]
    return row, stamp


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def labels(page, url, row):
    if (f'rel="canonical" href="{url}"' not in page or "</html>" not in page or "\ufffd" in page
            or page.count('class="product-spec-grid__item-title"') != len(SPEC)):
        raise ValueError("Incomplete or unexpected game page")
    specs = re.findall(r'<div class="product-spec-grid__item-title">([^<>]*)</div>\s*'
                       r'<div class="product-spec-grid__item-description[^"]*"[^>]*>(.*?)</div>', page, re.S)
    if [clean(title) for title, _ in specs] != SPEC:
        raise ValueError("Unexpected specification headings")
    release, duration, players, vendor, ages = [clean(value) or None for _, value in specs]
    if not players or any(len(label or "") > 100 for label in (release, duration, players, vendor, ages)):
        raise ValueError("Missing player count or unexpected game label")
    prices = re.findall(r'<span class="f-price-item f-price-item--sale game-h4">([^<]+)</span>', page)
    if not prices or clean(prices[0]) != "$" + row["price_aud"]:
        raise ValueError("Page and feed prices disagree")
    (attrs, text), = re.findall(r'id="ProductSubmitButton-template--[0-9]+__main"([^>]*)>\s*'
                                r'<span class="btn__text">(.*?)</span>', page, re.S)
    button = clean(text)
    if (button not in ("Add to cart", "Pre-order", "Sold out") or ("disabled" in attrs and button != "Sold out")
            or ("btn--preorder" in attrs) != (button == "Pre-order")):
        raise ValueError("Unexpected purchase button")
    return dict(row, url=url, players=players, ages=ages, play_time=duration, release=release,
                vendor=vendor, button=button)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, argument in (("search", "query"), ("game", "handle")):
        cmd = commands.add_parser(name, allow_abbrev=False)
        cmd.add_argument(argument)
        if name == "search":
            cmd.add_argument("--literal", action="store_true", help="Keep the original spelling and punctuation")
        cmd.add_argument("--json", action="store_true")
    url = BASE + "/"
    opts = dict(allowed_hosts=[HOST], timeout=15)

    def meta():
        return provenance(url, "Gameology", licence=TERMS)

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            term = args.query.strip() if args.literal else plain(args.query)
            if not any(c.isalnum() for c in term) or max(len(term), len(args.query.strip())) > 100:
                raise Invalid("Enter 1 to 100 characters including a letter or number")
            url = BASE + "/search/suggest.json?" + urlencode({
                "q": term, "resources[type]": "product", "resources[limit]": LIMIT})
            rows, skipped = suggestions(fetch_json(url, max_bytes=500000, **opts))
            info = dict(meta(), total=None, paging_complete=False,
                        note="Partial shop suggestions. May include expansions or other products. Source date unknown.")
            info.update(skipped_count=len(skipped), skipped=skipped)
            if any("price_min" in row for row in rows):
                info["note"] += " Suggestion currency unconfirmed. Check game for AUD prices."
            if skipped:
                info["note"] += f" Skipped {len(skipped)}: " + ", ".join(skipped) + "."
            if not rows:
                info["note"] = "No suggestions listed. Availability unknown. " + info["note"]
        else:
            if not HANDLE.fullmatch(args.handle):
                raise Invalid("Use the product handle from search")
            product = BASE + "/products/" + args.handle
            url = product + ".json"
            data = fetch_json(url, max_bytes=500000, **opts)
            now = datetime.now(timezone.utc)
            row, stamp = edition(data, args.handle, now)
            url = product
            page = fetch_text(url, max_bytes=3500000, **opts)
            rows = [labels(page, url, row)]
            info = dict(meta(), total=1, paging_complete=True, latest_data=None, product_feed=url + ".json", note=NOTE)
            if now - datetime.fromisoformat(stamp.replace("Z", "+00:00")) > timedelta(days=90):
                info["note"] += " Product feed update over 90 days old. Price may be stale."
        return result_envelope(rows, dict(info, returned=len(rows)))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if code == 5 and not exc.limited and exc.status == 404 and args.command == "game":
            code = 2
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        return error_envelope(6, f"Cannot verify Gameology listing: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{returned} returned | {note}".format(**info))
        for row in data["results"]:
            if "handle" in row:
                print("{title} | {category} | {handle} | {url}".format(**row))
                if "price_min" in row:
                    print("  Suggestion price", row["price_min"], "to", row["price_max"], "(currency unconfirmed)")
            else:
                print("{title} | AUD {price_aud} | {button}".format(**row))
                if "sku" in row:
                    print("SKU", row["sku"])
                for label in ("players", "ages", "play_time", "release", "vendor"):
                    print(label.replace("_", " ").capitalize(), row[label] or "unknown")
                print(info["product_feed"])
        print("{source_url} retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
