#!/usr/bin/env python3
"""Read the Gold Coast Baby by the Beach Hire price list and delivery minimum."""
import argparse
from datetime import datetime, timedelta, timezone
from html import unescape
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import html
import unicodedata
import nzfetch

HOST = "www.babybythebeachhire.com.au"
BASE = "https://" + HOST
URL = BASE + "/pages/pricelist"
FAQ = BASE + "/pages/faq"
INDEX = BASE + "/sitemap.xml"
OWNER = "Baby by the Beach Hire"
SERVICE = "CARSEAT INSTALLATION & SAFETY SERVICE"
GROUPS = {"BEDDING": 8, "LINEN": 1, "CARSEATS": 4, SERVICE: 2, "HIGHCHAIRS & DINING": 8,
          "PRAMS - Single": 5, "PRAMS - Double": 4, "SAFETY & BATHING": 8, "BEACH STUFF": 9, "TOYS": 7}
NIGHTS = ["1 to 4 nights", "5 to 9 nights", "10 to 14 nights", "15 to 21 nights", "22 to 31 nights"]
CAPSULE = "Maxi Cosi Baby Capsule"
NOTE = ("Gold Coast, QLD. Published base prices in AUD for the whole hire period. Extras such as linen "
        "and delivery can change the total. No availability, suitability or safety assessment. "
        "Dates refer to sitemap changes only. The FAQ may be older. Current terms and effective dates unknown.")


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
    return nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=12, max_bytes=500000)


def page_map(index):
    root = ET.fromstring(index)
    path, = [e.text for e in root.findall("./{*}sitemap/{*}loc")
             if e.text and re.fullmatch(re.escape(BASE) + r"/sitemap_pages_1\.xml\?from=\d+&to=\d+", e.text)]
    return path


def dates(xml, now):
    root = ET.fromstring(xml)
    stamps = []
    for path in (URL, FAQ):
        stamp, = [e.findtext("{*}lastmod") for e in root.findall("{*}url") if e.findtext("{*}loc") == path]
        when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if not when.tzinfo or when > now:
            raise ValueError("Invalid date or price list over a year old")
        stamps.append(stamp)
    return stamps


def verify(page, url):
    if (f'rel="canonical" href="{url}"' not in page or "</html>" not in page or "\ufffd" in page
            or 'rel="next"' in page):
        raise ValueError("Wrong or incomplete hire page")


def minimum(page):
    verify(page, FAQ)
    text = " ".join(unescape(re.sub(r"<[^>]*>", " ", page)).split())
    price, = re.findall(r"What is the minimum order amount\? (\$[1-9][0-9]*) minimum order for an order "
                        r"that requires delivery\. There is no minimum order for customer collection\. "
                        r"Call us to place a customer collection order that is less than \1\.", text)
    if "Minimum order of " + price + "." not in text:
        raise ValueError("Inconsistent delivery minimum")
    return price


def hire_rates(item, values):
    rates = {}
    monthly = {}
    for i, (band, price) in enumerate(zip(NIGHTS, values)):
        if item == CAPSULE and i < 4:
            price, months, extra = price.split()
            if months != f"{3*(i+1)}mths" or not re.fullmatch(r"\$[1-9][0-9]*", extra):
                raise ValueError("Changed capsule duration or price")
            monthly[months] = extra
        if not re.fullmatch(r"\$[1-9][0-9]*\.[0-9]{2}", price):
            raise ValueError("Unexpected hire price")
        rates[band] = price
    return dict(rates, **monthly)


def prices(page):
    verify(page, URL)
    table, = re.findall(r"<table\b.*?</table>", page, re.S)
    if page.count("<table") != 1 or table.count("colspan") != 1 or "rowspan" in table:
        raise ValueError("Unexpected table or cell span")
    grid = ET.fromstring(table.replace("<br>", " ").replace('<meta charset="utf-8">', " "))
    body, = grid
    if (body.tag != "tbody" or len(body) != 1 + len(GROUPS) + sum(GROUPS.values())
            or len(body[0]) != 2 or body[0][1].get("colspan") != "5"
            or "hire duration - not per night" not in " ".join(" ".join(body[0].itertext()).split())
            or any(t.tag not in ("table", "tbody", "tr", "td", "p", "strong", "span", "em", "div") for t in grid.iter())):
        raise ValueError("Changed duration guide, layout or row count")
    rows = []
    section = None
    left = 0
    for tr in body[1:]:
        if tr.tag != "tr" or [c.tag for c in tr] != ["td"] * 6:
            raise ValueError("Incomplete price row")
        label, *values = [" ".join(" ".join(cell.itertext()).split()) for cell in tr]
        if not label:
            raise ValueError("Missing row label")
        if not left:
            if label not in GROUPS or values != ([""] * 5 if label == SERVICE else NIGHTS):
                raise ValueError("Unknown group or changed hire periods")
            section, left = label, GROUPS[label]
            continue
        left -= 1
        if section == SERVICE:
            if (not label.startswith("OUR hired carseats at ") or any(values[1:])
                    or not re.fullmatch(r"FREE|\$[1-9][0-9]* for up to [1-9]", values[0])):
                raise ValueError("Unexpected fitting fee")
            rates = {"service": values[0]}
        else:
            rates = hire_rates(label, values)
        rows.append(dict(group=section, item=label, rates=rates))
    if (left or {r["group"] for r in rows} != set(GROUPS)
            or len({(r["group"], r["item"]) for r in rows}) != len(rows)
            or [r["group"] for r in rows if r["item"] == CAPSULE] != ["CARSEATS"]):
        raise ValueError("Missing or repeated price rows")
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("query", help="part of an item or group name")
    parser.add_argument("--json", action="store_true")
    source = URL

    def meta():
        return provenance(source, OWNER, licence="Copyright Baby by the Beach Hire")

    try:
        query = plain(parser.parse_args(argv).query)
        if not any(c.isalnum() for c in query):
            raise Invalid("Enter an item or group name")
        rows = prices(fetch(URL))
        found = [r for r in rows if query in plain(r["item"]) or query in plain(r["group"])]
        if not found:
            raise Invalid("No matching price-list row. Try a shorter item name.")
        source = FAQ
        limit = minimum(fetch(FAQ))
        source = INDEX
        source = page_map(fetch(INDEX))
        now = datetime.now(timezone.utc)
        stamp, faq_stamp = dates(fetch(source), now)
        date_url, source = source, URL
        info = dict(meta(), total=len(rows), returned=len(found), paging_complete=True, latest_data=stamp,
                    faq_url=FAQ, faq_modified=faq_stamp, date_source=date_url, currency="AUD",
                    minimum_order_delivery=limit, collection="No minimum. Call for orders below " + limit, note=NOTE)
        if now - datetime.fromisoformat(stamp.replace("Z", "+00:00")) > timedelta(days=365):
            info["note"] += " Stale price guide. Current charges unknown."
        return result_envelope(found, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta(), retry_after=exc.retry_after)
    except (ValueError, AttributeError, IndexError, ET.ParseError) as exc:
        return error_envelope(6, f"Could not verify price list: {exc}", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("{returned} of {total} | {note}".format(**info))
        for row in data["results"]:
            print(row["group"], row["item"], sep=" | ")
            print("  " + " | ".join(f"{key} {price}" for key, price in row["rates"].items()))
        print("Delivery minimum order {minimum_order_delivery} | Collection {collection}".format(**info))
        print("{source_url} modified {latest_data} | {faq_url} modified {faq_modified}".format(**info))
        print("{date_source} | retrieved {retrieved_at}".format(**info))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
