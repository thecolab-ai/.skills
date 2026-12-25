#!/usr/bin/env python3
"""Read Merlo Coffee Australia's Coffee Beans collection by name, pack and grind."""
import html
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch

HOST = "www.merlo.com.au"
ROOT = "https://" + HOST
URL = ROOT + "/collections/coffee-beans"
FEED = URL + "/products.json?limit=100&page="
RIGHTS = "Merlo Coffee Pty Ltd and/or its suppliers. All rights reserved. " + ROOT + "/policies/terms-of-service"
NOTE = ("Coffee Beans collection only. Online availability flag, no store inventory. "
        "Feed timestamps can be request times. Product and price dates unknown. Excludes delivery and subscription offers.")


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


def read_collection():
    items, seen = [], set()
    for page in range(1, 7):
        payload = empty_page.no_error(nzfetch.fetch_json(FEED + str(page), timeout=12, max_bytes=5000000, allowed_hosts={HOST}, same_page=True))
        rows = payload.get("products") if isinstance(payload, dict) else None
        if not isinstance(rows, list) or "errors" in payload or "error" in payload:
            raise ValueError(f"Unverified collection page {page}")
        if not rows:
            # The feed gives no count. A blank page only ends the list after a page that was not full.
            if not items or full:
                raise ValueError(f"Nothing on collection page {page}, and no count to confirm the end")
            return items, page - 1
        full = len(rows) >= 100
        for row in rows:
            pid = row.get("id") if isinstance(row, dict) else None
            if type(pid) is int:
                if pid in seen:
                    raise ValueError("Repeated product while paging")
                seen.add(pid)
            items.append(row)
    raise ValueError("Page limit reached before end of collection")


def label(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value or not value.isprintable():
        raise ValueError("Missing or unreadable label")
    return value.strip()


def check_product(p):
    if type(p["id"]) is not int or p["id"] <= 0 or not re.fullmatch("[a-z0-9-]+", label(p["handle"])):
        raise ValueError("Bad product identity")
    name = label(p["title"])
    size, grind = p["options"]
    if (size["position"] != 1 or size["name"].lower() not in ("select an option", "select a size")
            or grind["position"] != 2 or grind["name"].lower() != "select a grind"):
        raise ValueError("Changed pack/grind fields")
    if not isinstance(p["variants"], list) or not p["variants"]:
        raise ValueError("Missing variants")
    return name


def variant(p, name, v, now):
    if type(v["id"]) is not int or v["id"] <= 0 or v["product_id"] != p["id"]:
        raise ValueError("Unverified variant identity")
    pack, grind = label(v["option1"]), label(v["option2"])
    if (v["title"] != pack + " / " + grind or v.get("option3") is not None
            or type(v["available"]) is not bool):
        raise ValueError("Changed option or availability")
    if not re.fullmatch(r"\d+\.\d{2}", v["price"]):
        raise ValueError("Missing price")
    stamp = v.get("updated_at")
    try:
        updated = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if not updated.tzinfo or updated > now + timedelta(minutes=5):
            stamp = None
    except (AttributeError, TypeError, ValueError):
        stamp = None
    return dict(coffee=name, pack=pack, grind=grind, price_aud=v["price"],
                available_online=v["available"], updated_at=stamp,
                url=ROOT + "/products/" + p["handle"] + "?variant=" + str(v["id"]))


def parse(items, now):
    candidates, skipped, incomplete = [], [], []
    for pos, p in enumerate(items, 1):
        try:
            name = check_product(p)
        except (ValueError, KeyError, TypeError, AttributeError):
            title = p.get("title") if isinstance(p, dict) else None
            incomplete.append(f"Product {pos} ({title if isinstance(title, str) else 'unknown'})")
            continue
        variants = p["variants"]
        positions = [v.get("position") if isinstance(v, dict) else None for v in variants]
        if positions != list(range(1, len(variants) + 1)) or len(variants) >= 250:
            incomplete.append(name + " (variant coverage uncertain)")
        for i, v in enumerate(variants, 1):
            try:
                candidates.append(variant(p, name, v, now))
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                skipped.append(f"{name} variant {i}")
    ids = Counter(r["url"].split("?variant=")[1] for r in candidates)
    pairs = Counter((r["coffee"], r["pack"], r["grind"]) for r in candidates)
    rows = []
    for r in candidates:
        key = r["coffee"], r["pack"], r["grind"]
        if ids[r["url"].split("?variant=")[1]] > 1 or pairs[key] > 1:
            skipped.append(" / ".join(key) + " (duplicate)")
        else:
            rows.append(r)
    return rows, skipped, incomplete


def metadata():
    return provenance(URL, "Merlo Coffee", licence=RIGHTS)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("coffee", nargs="?", help="part of a coffee name")
    parser.add_argument("--pack", help="exact pack label, e.g. 200g Tin")
    parser.add_argument("--grind", help="part of a grind label, e.g. Plunger")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        for value in (args.coffee, args.pack, args.grind):
            if value is not None and not plain(value):
                raise Invalid("Supply non-empty filters")
        name, pack, grind = [plain(s) for s in (args.coffee, args.pack, args.grind)]
        items, pages = read_collection()
        rows, skipped, incomplete = parse(items, datetime.now(timezone.utc))
        results = [r for r in rows if name in plain(r["coffee"]) and grind in plain(r["grind"])
                   and (not pack or pack == plain(r["pack"]))]
        meta = metadata()
        meta.update(latest_data=None, currency="AUD", pages=pages, paging_complete=True, products=len(items),
                    total=None if incomplete else len(rows)+len(skipped), returned=len(results),
                    partial=bool(incomplete or skipped), skipped_count=len(skipped), skipped=skipped,
                    incomplete_products=incomplete, note=NOTE)
        if not results:
            if meta["partial"]:
                return error_envelope(6, "No verified match in incomplete collection", meta)
            return error_envelope(2, "No matching coffee, pack or grind in Coffee Beans", meta)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), metadata())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", metadata(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Coffee Beans: {exc}", metadata())


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print("Merlo Coffee", URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"] if m["total"] is not None else "unknown", "variants across", m["pages"], "data pages. Paging complete.")
        print(m["note"])
        if m["partial"]:
            print("Partial. Check", *m["incomplete_products"], *m["skipped"])
        for r in data["results"]:
            print(r["coffee"], r["pack"], r["grind"], "AUD " + r["price_aud"],
                  "available online" if r["available_online"] else "unavailable online",
                  "feed timestamp " + (r["updated_at"] or "unknown"), r["url"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
