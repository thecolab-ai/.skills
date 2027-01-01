#!/usr/bin/env python3
"""Search the Holiday Parks New Zealand directory or read one park listing."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://holidayparks.co.nz"
INDEX = ROOT + "/sitemap_index.xml"
MAP = ROOT + "/operator-sitemap.xml"
LISTINGS = ROOT + "/park/"
PUBLISHER = "Holiday Parks New Zealand"
LICENCE = "Copyright Holiday Parks New Zealand. No open licence identified."
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"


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


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, timeout=15, allowed_hosts={"holidayparks.co.nz"})
    target, expected = urlsplit(final), urlsplit(url)
    if (target.scheme != "https" or target.hostname != expected.hostname or target.query
            or target.path.removesuffix("/") != expected.path.removesuffix("/")):
        raise ValueError("Redirect changed the sitemap or park listing")
    return body.decode("utf-8")


def locations(xml, root_tag, row_tag, skipped=None):
    root = ET.fromstring(xml)
    namespace, _, tag = root.tag.rpartition("}")
    if not namespace.endswith("/schemas/sitemap/0.9") or tag != root_tag:
        raise ValueError("Missing or unexpected sitemap")
    if len(root) == 0 or (root.text or "").strip() or any((row.tail or "").strip() for row in root):
        raise ValueError("Missing or unexpected sitemap")
    urls = {}
    for pos, row in enumerate(root, 1):
        if row.tag != namespace + "}" + row_tag:
            raise ValueError("Unexpected sitemap structure")
        locs = row.findall(namespace + "}loc")
        url = (locs[0].text or "").strip() if len(locs) == 1 else ""
        date = row.findtext(namespace + "}lastmod")
        try:
            if not url or url in urls:
                raise ValueError("Missing or repeated sitemap URL")
            if row_tag == "url":
                if not re.fullmatch(re.escape(LISTINGS) + SLUG + "/", url):
                    raise ValueError("Unexpected park listing URL")
                if len(row.findall(namespace + "}lastmod")) > 1:
                    raise ValueError("Multiple page modification dates")
                modified(date)
        except ValueError as exc:
            if skipped is None:
                raise
            slug = url[len(LISTINGS):-1] if url.startswith(LISTINGS) and url.endswith("/") else ""
            skipped.append(dict(position=pos, slug=slug if re.fullmatch(SLUG, slug) else None, reason=str(exc)))
            continue
        urls[url] = date
    if not urls:
        raise ValueError("No verifiable sitemap entries")
    return urls


def modified(text):
    if not text:
        raise ValueError("Missing page modification date")
    stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
        raise ValueError("Undated or future page modification")
    return stamp


def search_key(text):
    # The directory uses both picton-top10 and ...-top-10 spellings.
    return re.sub(r"\btop 10\b", "top10", plain(text))


def directory(query, skipped):
    if query is not None and not plain(query):
        raise InputError("Supply a park name or omit the search term")
    maps = locations(fetch(INDEX), "sitemapindex", "sitemap")
    if [url for url in maps if "/operator-sitemap" in url] != [MAP]:
        raise ValueError("Park sitemap missing, moved or split into multiple pages")
    urls = locations(fetch(MAP), "urlset", "url", skipped)
    term = plain(query)
    alias = search_key(query)
    records = []
    for url, date in urls.items():
        slug = url[len(LISTINGS):-1]
        if term in plain(slug) or alias in search_key(slug):
            records.append({"slug": slug, "url": url, "page_modified": date})
    if not records and skipped:
        raise ValueError("Cannot verify a match in an incomplete park sitemap")
    if not records:
        raise InputError("No matching URL in this directory. Try a shorter park name.")
    return records, len(urls) + len(skipped)


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", fragment)).split())


def field(page, pattern, label):
    matches = re.findall(pattern, page, re.S)
    if len(matches) != 1 or not clean(matches[0]):
        raise ValueError(f"Missing, duplicate or empty {label}")
    return clean(matches[0])


def detail(page, url, skipped):
    if "</html>" not in page:
        raise ValueError("Incomplete listing page")
    canonical = field(page, r'<link rel="canonical" href="([^"]+)"', "canonical URL")
    if canonical != url:
        raise ValueError("Page does not match the requested park")
    date = field(page, r'<meta property="article:modified_time" content="([^"]+)"', "modification date")
    modified(date)
    name = field(page, r'<h1 [^>]*class="operator-title">(.*?)</h1>', "park name")
    address = field(page, r'<span class="operator-address">(.*?)</span>', "address")
    location = field(page, r'<span class="operator-location">(.*?)</span>', "location")
    page = re.sub(r"<(s|del|strike)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    prices = re.findall(r'<span class="operator-price-from">(.*?)</span>', page, re.S)
    if len(prices) > 1:
        raise ValueError("Conflicting price panels")
    price = clean(prices[0]) if prices else ""
    if price and not re.fullmatch(r"From \$\d+(?:\.\d{1,2})?/night", price):
        raise ValueError("Unexpected starting price format")
    if not price or not re.search(r"[1-9]", price):
        price = None
    hours = None
    if re.search(r"""class=["'][^"']*\bdetails-gadget-hours\b""", page):
        try:
            hours = field(re.sub(r"<br\s*/?>", " ", page, flags=re.I),
                          r'<p class="hours">\s*<strong>Open Hours:</strong>(.*?)</p>', "open hours")
        except ValueError as exc:
            skipped.append(dict(position=1, slug=url[len(LISTINGS):-1], field="open_hours", reason=str(exc)))
    features = []
    # Some listings omit both the facilities navigation and the panel.
    if re.search(r"""class=["'][^"']*details-gadget-facilities|(?:id|href)=["']#?(?:details-)?facilities["']|>\s*Park\s+Features\s*<""",
                 page, re.I):
        lists = re.findall(r'<div class="details-gadget-facilities facilities">\s*<ul>(.*?)</ul>', page, re.S)
        if len(lists) != 1 or not re.fullmatch(r"(?:\s*<li>[^<]*(?:<i [^>]*></i>)?[^<]*</li>)+\s*", lists[0]):
            raise ValueError("Missing or changed Park Features list")
        features = [clean(item) for item in re.findall(r"<li>(.*?)</li>", lists[0], re.S)]
        if not all(features):
            raise ValueError("Empty park feature")
    return {"name": name, "location": location, "address": address, "page_modified": date,
            "advertised_from": price, "open_hours": hours, "features": features,
            "feature_count": len(features) if features else None}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("list", help="find park URLs by slug fragment")
    search.add_argument("query", nargs="?")
    get = sub.add_parser("get", help="read a park using its exact listing slug")
    get.add_argument("slug")
    for cmd in (search, get):
        cmd.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        skipped = []
        if args.command == "list":
            url = MAP
            records, total = directory(args.query, skipped)
            coverage = "Only URLs in the park sitemap are searchable."
        else:
            if not re.fullmatch(SLUG, args.slug) or len(args.slug) > 200:
                raise InputError("Use an exact slug from list")
            url = LISTINGS + args.slug + "/"
            records = [detail(fetch(url), url, skipped)]
            total = 1
            coverage = "Listing only. Price validity and availability unknown. Currency shown as $ by the source."
            if not records[0]["features"]:
                coverage += " No Park Features panel. Facilities unknown."
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if exc.status == 404 and url.startswith(LISTINGS):
            code = 2
        message, retry = str(exc), exc.retry_after
    except (ValueError, ET.ParseError) as exc:
        code, message, retry = 6, f"Source format error: {exc}", None
    else:
        latest = max((row["page_modified"] for row in records), key=modified, default=None)
        meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=latest)
        meta.update(total=total, returned=len(records), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped, coverage=coverage)
        if args.json:
            print(json.dumps(result_envelope(records, meta), ensure_ascii=False))
        else:
            print(f"{coverage} Showing {len(records)} of {total}. Latest page modification {latest or 'unknown'}.")
            if skipped and args.command == "list":
                print("Skipped listings", len(skipped))
            for skip in skipped:
                if "field" in skip:
                    print("Skipped field", skip["field"], skip["reason"])
                else:
                    print("Skipped listing", skip["position"], skip["slug"] or "(unnamed)", skip["reason"])
            for row in records:
                if args.command == "list":
                    print(row["slug"], row["page_modified"], row["url"])
                else:
                    print(row["name"], row["location"], row["address"], sep="\n")
                    if row["open_hours"]:
                        print("Open hours", row["open_hours"])
                    print("Starting price", row["advertised_from"] or "unknown")
                    print(f"Park features ({row['feature_count']})" if row["features"] else "Park features unknown")
                    for feature in row["features"]:
                        print(f"- {feature}")
            print(url, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(f"{url} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
