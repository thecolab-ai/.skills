#!/usr/bin/env python3
"""Find Wilson Parking NZ pages and read a single published parking schedule."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.wilsonparking.co.nz"
ROOT = f"https://{HOST}/"
INDEX = ROOT + "sitemap.xml"
PARKS = ROOT + "parking-locations/"
OWNER = "Wilson Parking New Zealand"
PATH_PATTERN = r"[A-Za-z0-9-]+/[A-Za-z0-9-]+/[A-Za-z0-9-]+"
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def directory(xml):
    root = ET.fromstring(xml)
    namespace, _, local = root.tag.rpartition("}")
    prefix = namespace + "}"
    require(namespace.endswith("/schemas/sitemap/0.9") and local == "urlset", "Unexpected sitemap or paging")
    links = {}
    for entry in root:
        loc = entry.findtext(prefix + "loc")
        require(entry.tag == prefix + "url" and loc and len(entry.findall(prefix + "loc")) == 1,
                "Invalid sitemap entry")
        if "/parking-locations/" not in loc:
            continue
        require(loc.startswith(PARKS) and loc.endswith("/"), "Unexpected location link")
        key = loc[len(PARKS):-1]
        if re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9-]+", key):
            continue  # area index
        require(re.fullmatch(PATH_PATTERN, key) and key not in links, "Unexpected or duplicate location")
        modified = entry.findtext(prefix + "lastmod", "").strip()
        try:
            if not datetime.fromisoformat(modified.replace("Z", "+00:00")).tzinfo:
                modified = None
        except ValueError:
            modified = None
        links[key] = dict(key=key, page_modified=modified, url=loc)
    require(links, "Missing location links")
    return list(links.values())


def text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def single(pattern, markup, field):
    values = re.findall(pattern, markup, re.S)
    require(len(values) == 1, f"Expected one {field}")
    return values[0]


def rows(markup, *, tariff=False):
    # A flex row contains adjacent divs. Never shift a missing price to the next method.
    parts = re.split(r'<div class="d-flex py-2 border-bottom\s*">', markup)
    require(len(parts) > 1 and not text(parts[0]), "Changed grid")
    if tariff:
        require(not parts[0].strip(), "Unexpected tariff wrapper")
    cell = r'<div(?: class="(?:flex-1|cell-w)")?>([^<>]*)</div>'
    for i, part in enumerate(parts[1:], 1):
        if tariff:
            # Only the row and (on the last row) grid may close around the cells.
            # Stripping arbitrary wrappers would revive hidden or deleted prices.
            expected = "</div></div>" if i == len(parts) - 1 else "</div>"
            require("".join(re.sub(cell, "", part).split()) == expected, "Unexpected tariff markup")
        fields = re.findall(cell, part)
        cells = [text(x) for x in fields]
        require(cells and cells[0] and " ".join(filter(None, cells)) == text(part), "Incomplete row")
        yield cells


def product(block, title):
    summary = text(single(r'<div class="accordionBlock-item-summary[^"]*">(.*?)</div>',
                          block, "summary"))
    require(title and summary, "Missing product or summary")
    if title == "Monthly" and summary == "Get a quote" and text(block) == title + " " + summary:
        return dict(product=title, summary=summary, bands=[], conditions=None)
    parts = block.split('<div class="parkingServiceBlock-timelist mb-3">')
    require(len(parts) == 2, "Missing tariff grid")
    methods = [text(x) for x in re.findall(r'<div class="fsp-14 [^"]*cell-w">(.*?)</div>', parts[0], re.S)]
    require(methods and len(methods) == len(set(methods)) and set(methods) <= {"ParkMate", "Machine"}
            and text(parts[0]) == " ".join([title, summary, *methods]), "Changed payment columns")
    grid, sep, tail = parts[1].partition("<div>")
    require(sep, "Missing conditions block")
    bands = []
    for label, *prices in rows(grid, tariff=True):
        require(len(prices) == len(methods), "Misaligned rate")
        if not any(prices) and re.search(r"\bFREE$", label, re.I):
            prices = [None] * len(methods)
        else:
            require(all(re.fullmatch(r"\$\d+\.\d{2}", p) for p in prices), "Missing or invalid rate")
        bands.append(dict(label=label, prices=dict(zip(methods, prices))))
    require("cell-w" not in tail and "border-bottom" not in tail, "Unexpected extra rate")
    return dict(product=title, summary=summary, bands=bands, conditions=text(tail) or None)


def schedule(page, url):
    require("</html>" in page and single(r'<link href="([^"]+)" rel="canonical"', page,
                                       "canonical URL") == url, "Incomplete or different car park")
    name = text(single(r'<h1 class="parking-title">(.*?)</h1>', page, "name"))
    address = text(single(r'<h2 class="parking-address">(.*?)</h2>', page, "address"))
    require(name and address, "Missing site details")
    rates = single(r'(?:>\s*Parking Rates|<section [^>]*id="parkingServiceBlock-accordion"[^>]*>'
                   r'\s*<h5 class="mb-3">\s*Car Park Details)\s*</h5>(.*?)</section>', page, "rate section")
    prefix, *blocks = re.split(r'<div class="[^"]*parkingServiceBlock-item-title">', rates)
    require(not text(prefix) and len(blocks) == page.count("parkingServiceBlock-item-title"),
            "Unexpected rate layout")
    products, skipped = [], []
    for block in blocks:
        title = text(single(r'^(.*?)</div>', block, "product"))
        require(title, "Missing product name")
        try:
            products.append(product(block, title))
        except ValueError as exc:
            skipped.append(f"{title} ({exc})")
    require(any(p["bands"] for p in products), "No verified tariff grid. " + ", ".join(skipped))
    # Kilbirnie Plaza spells the details heading "Cark Park Details".
    details_heading = r'<h5>\s*(?:About Car Park|Cark? [Pp]ark Details)\s*</h5>'
    opening = single(r'>\s*(?:Opening Hours|Hours of [Oo]perations?)\s*</h5>(.*?)'
                     + details_heading, page, "opening hours")
    hours = {}
    for day, *details in rows(opening):
        require(day not in hours and details and all(details), "Incomplete or duplicate hours")
        hours[day] = details
    notes = text(single(details_heading + r'(.*?)</section>', page, "park details"))
    require(notes, "Missing car park notes")
    return products, dict(name=name, address=address, opening_hours=hours, park_details=notes,
                          skipped_products=skipped)


def read(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["search", "rates"])
    parser.add_argument("value", help="words in the location URL for search, exact key for rates")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        terms = args.value.casefold().replace("-", " ").split()
        if args.command == "rates":
            if not re.fullmatch(PATH_PATTERN, args.value) or len(args.value) > 250:
                raise Invalid("Use the exact three-part key from search")
            url = PARKS + args.value + "/"
        elif not terms or not any(c.isalnum() for c in args.value):
            raise Invalid("Enter location words")
        page = nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=12, max_bytes=3_000_000)
        meta = provenance(url, OWNER, licence="Copyright Wilson Parking")
        if args.command == "search":
            links = directory(page)
            results = [link for link in links if all(t in link["key"].casefold() for t in terms)]
            if not results:
                raise Invalid("No matching URL in sitemap. Car park existence unknown.")
            meta.update(total=len(links), note="URL matches only. Page edits do not confirm rates or operation.")
            if any(link["page_modified"] is None for link in results):
                meta["partial"] = True
                meta["note"] += " Some page modification times are unknown."
        else:
            results, details = schedule(page, url)
            hours = details["opening_hours"]
            missing = [] if "Mon - Sun" in hours else [day for day in DAYS if day not in hours]
            skipped = details["skipped_products"]
            meta.update(details, currency="NZD", time_zone="Pacific/Auckland", effective_date=None,
                        total=len(results) + len(skipped), partial=bool(missing or skipped), missing_days=missing,
                        note="Undated rates and conditions may change. Entrance signs apply.")
            if skipped:
                meta["note"] += f" Partial rates. Skipped {len(skipped)}: " + ", ".join(skipped) + "."
            if missing:
                meta["note"] += " Partial schedule. Hours unknown for " + ", ".join(missing) + "."
        meta.update(returned=len(results), paging_complete=True)
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        if url != INDEX and exc.status == 404 and not exc.limited:
            return error_envelope(2, "Car park page not found (HTTP 404). Check the key with search.",
                                  provenance(url, OWNER))
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify Wilson Parking data: {exc}", provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = read(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{m['returned']}/{m['total']} | {m['note']}")
        if "name" in m:
            print(m["name"], m["address"], "NZD", "Pacific/Auckland", sep=" | ")
            print(m["park_details"])
            for day, values in m["opening_hours"].items():
                print(day, *values, sep=" | ")
        for row in data["results"]:
            if "key" in row:
                print(row["key"], row["page_modified"] or "unknown", row["url"], sep=" | ")
                continue
            print(row["product"], row["summary"], sep=" | ")
            for band in row["bands"]:
                print(band["label"], *(f"{k} {v}" for k, v in band["prices"].items() if v is not None), sep=" | ")
            if row["conditions"]:
                print(row["conditions"])
        print(f"© {OWNER} | {m['source_url']} | retrieved {m['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
