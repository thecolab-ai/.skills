#!/usr/bin/env python3
"""Read the latest monthly WiseList Basket Test for one Australian city."""
import unicodedata
import argparse
import csv
from datetime import datetime
from decimal import Decimal
import html
import io
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.wiselist.app"
PAGE = ROOT + "/how-we-measure/"
CREDIT = "The WiseList Basket Test, wiselist.app"
LICENCE = "Creative Commons Attribution 4.0 International (CC BY 4.0) — filtered and reformatted"
OPTIONS = dict(allowed_hosts=["www.wiselist.app"], timeout=15, max_bytes=800_000)
CITIES = dict(Sydney="nsw", Melbourne="vic", Brisbane="qld", Adelaide="sa",
              Perth="wa", Hobart="tas", Darwin="nt")
CHAINS = ["Woolworths", "Coles", "ALDI"]
FIELDS = ("run priced_on region category item spec store product sku pack shelf_price unit_price "
          "line_price on_special converted carried other_capitals note").split()
NOTE = ("Monthly sample only. Specials can include member prices. Check conversion, carry and other-capital "
        "flags and notes. Line prices represent the test quantity. Totals cover the full basket. No stock data.")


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


def city_row(page, table, region):
    tables = re.findall(r'<table class="' + table + r'">(.*?)</table>', page, re.S)
    markup, = [t for t in tables if re.findall("<th>(.*?)</th>", t)[:4] == ["Region", *CHAINS]]
    matches = []
    for block in re.findall(r"<tr\b[^>]*>(.*?)</tr>", markup, re.S):
        cells = [" ".join(html.unescape(re.sub("<[^>]+>", " ", s)).split())
                 for s in re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.S)]
        if cells and cells[0] == region:
            if len(cells) != (7 if table == "hwm-glance" else 4):
                raise ValueError("Incomplete comparison row")
            matches.append(cells[1:5])
    row, = matches
    values = dict(zip(CHAINS, row))
    if table == "hwm-glance":
        headings = re.findall("<th>(.*?)</th>", markup)
        values["Split"] = row[3] if headings[4:5] == ["Split by Store"] else None
    return values


def resolve(page, city, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete monthly listing")
    stamp, = re.findall(r"<h2>Latest run: grocery prices for the week of (\d+ \w+ \d{4})</h2>", page)
    day = datetime.strptime(stamp, "%d %b %Y").date()
    if day > today:
        raise ValueError("Latest test is dated in the future")
    count, = re.findall(r"<h2>The basket: ([1-9]\d*) everyday items</h2>", page)
    state = CITIES[city]
    region = city + " " + state.upper()
    month = day.strftime("%Y-%m")
    url = f"{ROOT}/wp-json/wiselist/v1/basket-test/{month}-{state}.csv"
    if f'href="{url}"' not in page:
        raise ValueError("Latest city CSV missing")
    prices = city_row(page, "hwm-glance", region)
    locations = city_row(page, "hwm-stores", region)
    if city in ("Hobart", "Darwin"):
        if prices.pop("ALDI") != "no ALDI" or "doesnt trade" not in plain(locations.pop("ALDI")):
            raise ValueError("Changed ALDI coverage")
    if not all(re.search(r"postcode \d{4}", value) for value in locations.values()):
        raise ValueError("Missing pricing location")
    split = prices.pop("Split")
    return url, day.isoformat(), int(count), prices, locations, split


def breakdown(raw, city, day, count, prices, split):
    if not raw.endswith(b"\n"):
        raise ValueError("Incomplete CSV")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig", "replace"), newline=""), strict=True)
    if next(reader, None) != FIELDS:
        raise ValueError("Unexpected CSV header")
    totals, items, rows = {}, {}, []
    skipped, splits = [], []
    amounts = {chain: [] for chain in prices}
    month = day[:7]
    summary = False
    for cells in reader:
        if not cells:
            summary = True
            continue
        if not summary and len(cells) < 3:
            skipped.append(f"CSV row {reader.line_num} (unreadable line)")
            continue
        if len(cells) < 3 or cells[0] != month or cells[2] != city:
            raise ValueError("Wrong city, month or encoding")
        if summary:
            if len(cells) != 13 or cells[3] not in ("TOTAL", "INFO") or "\ufffd" in "".join(cells):
                raise ValueError("Unexpected CSV footer")
            chain = cells[6]
            if (cells[3], chain) == ("TOTAL", "Split"):
                splits.append((cells[4], cells[12]))
                continue
            if (cells[3], chain) == ("INFO", "All three"):
                continue
            if (not re.fullmatch(r"[0-9]+\.[0-9]{2}", cells[12]) or chain not in prices or chain in totals or cells[3] != "TOTAL"
                    or cells[4] != f"All {count} items at {chain}" or "$" + cells[12] != prices[chain]):
                raise ValueError("Basket totals differ from listing")
            totals[chain] = cells[12]
            continue
        row = dict(zip(FIELDS, cells))
        chain = row.get("store", "")
        label = f"CSV row {reader.line_num} {chain} {row.get('item') or '(unknown item)'}"
        if chain not in prices or not all(v.strip() and "\ufffd" not in v for v in cells[3:6]):
            skipped.append(label + " (invalid item or store)")
            continue
        key = (row["category"], row["item"], row["spec"])
        chains = items.setdefault(key, set())
        if chain in chains:
            raise ValueError("Duplicate store and item")
        chains.add(chain)
        if len(cells) == len(FIELDS) and re.fullmatch(r"[0-9]+\.[0-9]{2}", row["line_price"]):
            amounts[chain].append(Decimal(row["line_price"]))
        if (len(cells) != len(FIELDS) or "\ufffd" in "".join(cells) or row["priced_on"] != day
                or not all(v.strip() for v in cells[7:9])
                or any(not re.fullmatch(r"[0-9]+\.[0-9]{2}", v) for v in (cells[10], cells[12]))
                or any(v not in ("yes", "no") for v in cells[13:17])):
            skipped.append(label + " (invalid product, date, price or flags)")
            continue
        rows.append(row)
    if (len(rows)+len(skipped) != count*len(prices) or totals.keys() != prices.keys()
            or len(items) > count or (not skipped and len(items) != count)):
        raise ValueError("Incomplete city basket")
    for chain, amount in totals.items():
        if len(amounts[chain]) == count and sum(amounts[chain]) != Decimal(amount):
            raise ValueError("Line prices disagree with published total")
    split_total = None
    if splits or split is None:
        if (len(splits) == 1 and splits[0][0].startswith("Split by Store")
                and re.fullmatch(r"\$[0-9]+\.[0-9]{2}", split or "") and "$" + splits[0][1] == split):
            split_total = splits[0][1]
        else:
            skipped.append("Split by Store (unverified summary)")
    return rows, totals, skipped, split_total


def select(rows, term):
    # Prefer the basket label, including inverted labels such as "Beef mince, regular".
    words = set(re.findall(r"\w+", term))

    def matches(value):
        name = plain(value)
        return term in name or (words and words.issubset(re.findall(r"\w+", name)))

    selected = [r for r in rows if matches(r["item"])]
    if selected:
        return selected, "item"
    # Show the other chain equivalents alongside a matched product.
    items = {(r["item"], r["spec"]) for r in rows if matches(r["product"])}
    if items:
        return [r for r in rows if (r["item"], r["spec"]) in items], "product"
    # Quantity wording can occur only in the specification, e.g. toilet paper / rolls.
    def with_spec(row):
        label = set(re.findall(r"\w+", plain(row["item"])))
        spec = set(re.findall(r"\w+", plain(row["spec"])))
        return words & label and all(w in spec or w+"s" in spec for w in words - label)

    return [r for r in rows if with_spec(r)], "item and specification"


def local_day():
    return datetime.now(ZoneInfo("Australia/Sydney")).date()


def fetch_report(url):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False, **OPTIONS)
    actual, expected = urlsplit(final), urlsplit(url)
    if (actual.hostname != expected.hostname or actual.path.rstrip("/") != expected.path.rstrip("/")
            or any(not k.startswith("utm_") for k, _ in parse_qsl(actual.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the monthly listing or city CSV")
    return raw


def listing():
    return fetch_report(PAGE).decode("utf-8", "replace")


def request(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("city", type=lambda s: plain(s).title(), choices=CITIES)
    parser.add_argument("item", nargs="?", help="Basket item or product name, e.g. milk")
    parser.add_argument("--json", action="store_true")
    url = PAGE

    def meta():
        return dict(provenance(url, CREDIT, licence=LICENCE), methodology=PAGE)

    try:
        args = parser.parse_args(argv)
        term = plain(args.item).strip()
        if args.item is not None and not term:
            raise Invalid("Supply an item name fragment")
        page = listing()
        url, day, count, prices, locations, split = resolve(page, args.city, local_day())
        stale = (local_day() - datetime.fromisoformat(day).date()).days > 45
        raw = fetch_report(url)
        rows, totals, skipped, split_total = breakdown(raw, args.city, day, count, prices, split)
        results, matched = select(rows, term)
        info = meta()
        info.update(latest_data=day, region=args.city, pricing_locations=locations, currency="AUD",
                    basket_items=count, full_basket_totals=totals, total=count*len(prices),
                    split_by_store_total=split_total, returned=len(results),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, matched_by=matched,
                    paging_complete=True, note=NOTE + (" Stale test week, over 45 days old." if stale else ""))
        if skipped:
            info["note"] += " Partial breakdown. Published totals cover the full basket."
        if not results:
            if len(rows) < info["total"]:
                return error_envelope(6, "No verified match in partial basket", info)
            raise Invalid("No matching basket item. Store availability unknown.")
        return result_envelope(results, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(),
                              retry_after=exc.retry_after)
    except (ValueError, IndexError, csv.Error) as exc:
        return error_envelope(6, f"Could not verify basket: {exc}", meta())


def main(argv):
    data = request(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], *data["meta"].get("skipped", []), file=sys.stderr)
    else:
        m = data["meta"]
        print(CREDIT, PAGE, LICENCE)
        print(m["source_url"], "retrieved", m["retrieved_at"])
        print(m["region"], "week of", m["latest_data"], "AUD", m["returned"], "of", m["total"], "lines")
        print(m["note"])
        if m["matched_by"] == "product":
            print("Matched by product name. Includes other chains for the same basket item.")
        if m["matched_by"] == "item and specification":
            print("Matched by basket item and specification.")
        if m["partial"]:
            print("Skipped", m["skipped_count"], *m["skipped"])
        for chain, total in m["full_basket_totals"].items():
            print(chain, m["pricing_locations"][chain], m["basket_items"], "items AUD", total)
        if m["split_by_store_total"] is not None:
            print("WiseList Split by Store, full basket AUD", m["split_by_store_total"])
        for row in data["results"]:
            print(row["item"], row["spec"], row["store"], row["product"], row["sku"], row["pack"] or "pack unknown",
                  "shelf AUD " + row["shelf_price"], row["unit_price"] or "unit price unknown",
                  "line AUD " + row["line_price"], *[key for key in FIELDS[13:17] if row[key] == "yes"],
                  row["note"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
