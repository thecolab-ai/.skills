#!/usr/bin/env python3
"""Filter a single public 2 Cheap Cars NZ inventory page."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.2cheapcars.co.nz"
ROOT = f"https://{HOST}"
URL = ROOT + "/home/all"
OWNER = "2 Cheap Cars"
NOTE = ("Undated advertisements only. Stock and final prices unconfirmed. "
        "+ORC* marks extra on-road costs. A missing marker does not imply inclusion. Check individual listing terms.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def one(pattern, body, label):
    values = re.findall(pattern, body, re.S)
    if len(values) != 1 or not clean(values[0]):
        raise ValueError(f"Missing or ambiguous {label}")
    return clean(values[0])


def car(tile):
    fields = re.findall(r'data-([a-z]+)="([^"]*)"', tile.partition(">")[0])
    data = {k: clean(v) for k, v in fields}
    required = {"km", "price", "year", "location", "model", "make"}
    if set(data) != required or len(fields) != len(required) or not all(data.values()):
        raise ValueError("Incomplete vehicle fields")
    if (not re.fullmatch(r"(?:19|20)[0-9]{2}", data["year"])
            or not re.fullmatch(r"[1-9][0-9]*", data["price"])
            or not re.fullmatch(r"[0-9]+", data["km"])):
        raise ValueError("Invalid vehicle numbers")
    price = int(data["price"])
    km = int(data["km"])
    title = one(r"<h3\b[^>]*>(.*?)</h3>", tile, "vehicle title")
    prefix = " ".join(data[k] for k in ("year", "make", "model"))
    if not (title.casefold() + " ").startswith(prefix.casefold() + " "):
        raise ValueError("Make, model or year disagrees with title")
    label = one(r'<div class="price-slot">(.*?)<div class="[^"]*vehicleinfobox">', tile,
                "advertised price").replace("$ ", "$")
    # Ignore the weekly finance badge, previous price and savings amount.
    match = re.fullmatch(r"(?:Was \$[\d,]+ Now )?\$([\d,]+)( \+ORC\*)?(?: Yes \$[\d,]+ Off)?", label)
    if not match or match[1] != f"{price:,}":
        raise ValueError("Changed or conflicting advertised price")
    specs = one(r'<p class="vehicle-specs">(.*?)</p>', tile, "specifications")
    if not specs.startswith(f"{km:,} km, ") or not specs.split(", ")[-1]:
        raise ValueError("Changed or conflicting mileage")
    location = one(r'<span class="vlocation">(.*?)</span>', tile, "dealer location")
    if location != data["location"]:
        raise ValueError("Dealer locations disagree")
    path = one(r'<a href="([^"]+)"[^>]*>\s*View Car\s*</a>', tile, "listing URL")
    if not re.fullmatch(r"/car/[0-9]+/[a-zA-Z0-9][a-zA-Z0-9.,'-]*", path):
        raise ValueError("Unexpected listing URL")
    return dict(listing_id=path.split("/")[2], url=ROOT + quote(path, safe="/,"),
                title=title, year=int(data["year"]), make=data["make"], model=data["model"],
                location=location, price_nzd=price, on_road_cost_marker="+ORC*" if match[2] else None,
                kilometres=km, specifications=specs)


def parse(page):
    if ("</html>" not in page or "\ufffd" in page
            or re.search(r"""rel=['"]next|[?&]page=\d""", page, re.I)):
        raise ValueError("Incomplete or paged inventory")
    total = int(one(r"<h1>Used Cars \(([0-9,]+) cars\)</h1>", page, "vehicle count").replace(",", ""))
    tiles = page.split('vehicle-tile-wide p-3"')[1:]
    if not total or len(tiles) != total or page.count('class="vehicle-specs"') != total:
        raise ValueError("Empty inventory or card count differs from published total")
    results = [car(tile) for tile in tiles]
    if len({r["listing_id"] for r in results}) != total:
        raise ValueError("Repeated listing identifier")
    return results


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--make", help="exact make, case insensitive")
    parser.add_argument("--model", help="exact model, case insensitive")
    parser.add_argument("--location", help="part of dealer location")
    parser.add_argument("--max-price", type=int, help="inclusive advertised price limit, whole NZD")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        filters = {}
        for key in ("make", "model", "location"):
            value = getattr(args, key)
            if value is not None:
                if not value.strip():
                    raise Invalid(f"Empty --{key}")
                filters[key] = value.strip().casefold()
        if args.max_price is not None and args.max_price < 1:
            raise Invalid("--max-price must be positive")
        if not filters and args.max_price is None:
            raise Invalid("Supply a make, model, dealer location or price ceiling")
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=6_500_000)
        cars = parse(page)
        results = cars
        for key, value in filters.items():
            results = [r for r in results if (value in r[key].casefold() if key == "location"
                                               else value == r[key].casefold())]
        if args.max_price is not None:
            results = [r for r in results if r["price_nzd"] <= args.max_price]
        if not results:
            raise Invalid("No matching advertisements on this page. Stock unknown.")
        meta = provenance(URL, OWNER)
        meta.update(currency="NZD", distance_unit="km", time_zone="Pacific/Auckland",
                    inventory_date=None, note=NOTE, total=len(cars), returned=len(results),
                    paging_complete=True)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify inventory: {exc}", provenance(URL, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{m['returned']}/{m['total']} advertisements | {NOTE}")
        for row in data["results"]:
            print(row["title"], row["location"], f"NZD ${row['price_nzd']:,}",
                  row["on_road_cost_marker"] or "ORC unknown", row["specifications"], row["url"], sep=" | ")
        print(f"{OWNER} | {URL} | retrieved {m['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
