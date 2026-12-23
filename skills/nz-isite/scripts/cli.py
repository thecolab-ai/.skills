#!/usr/bin/env python3
"""Find New Zealand visitor centres and read one public listing."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.isite.nz"
INDEX = ROOT + "/sitemap.xml"
MAPS = INDEX + "/sitemap/Dottie-Client-SilverStripe-Model-Listing-Listing/"
LISTINGS = ROOT + "/find-an-isite/listing/"
PUBLISHER = "Tourism New Zealand"
LICENCE = "Copyright Tourism New Zealand or licensors. Reuse and commercial use restricted."
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url):
    return nzfetch.fetch_text(url, timeout=15, allowed_hosts={"www.isite.nz"})


def locations(xml, root_tag, row_tag):
    root = ET.fromstring(xml)
    namespace, _, tag = root.tag.rpartition("}")
    if not namespace.endswith("/schemas/sitemap/0.9") or tag != root_tag or not len(root):
        raise ValueError("Missing or unexpected sitemap")
    urls = []
    for row in root:
        locs = row.findall(namespace + "}loc")
        if row.tag != namespace + "}" + row_tag or len(locs) != 1 or not locs[0].text:
            raise ValueError("Invalid sitemap row")
        urls.append(locs[0].text.strip())
    if len(set(urls)) != len(urls):
        raise ValueError("Duplicate sitemap entries")
    return urls


def normalise(value):
    ascii_text = "".join(c for c in unicodedata.normalize("NFD", value.casefold())
                         if not unicodedata.combining(c))
    return re.sub(r"[\s-]+", "-", ascii_text.strip()).replace("i-site", "isite")


def directory(query):
    if query is not None and not normalise(query).strip("-"):
        raise InputError("Supply a place name or omit the search term")
    maps = locations(fetch(INDEX), "sitemapindex", "sitemap")
    listing_maps = [url for url in maps if "Listing" in url]
    if listing_maps != [MAPS + "1"]:
        raise ValueError("Visitor centre sitemap missing, moved or split into multiple pages")
    urls = locations(fetch(listing_maps[0]), "urlset", "url")
    records = []
    for url in urls:
        if not url.startswith(LISTINGS) or not re.fullmatch(SLUG, url[len(LISTINGS):]):
            raise ValueError("Unexpected listing URL")
        slug = url[len(LISTINGS):]
        if query is None or normalise(query) in normalise(slug):
            records.append({"slug": slug, "url": url})
    if not records:
        raise InputError("No matching URL in this partial sitemap. Try a shorter place name.")
    return records, len(urls)


def clean(fragment):
    text = re.sub(r"<(?:br\b[^>]*|/p)>", "\n", fragment, flags=re.I)
    lines = html.unescape(re.sub(r"<[^>]*>", "", text)).splitlines()
    return "\n".join(" ".join(line.split()) for line in lines if line.strip())


def field(page, pattern, label, optional=False):
    matches = re.findall(pattern, page, re.S)
    if not matches and optional:
        return None
    if len(matches) != 1 or not clean(matches[0]):
        raise ValueError(f"Missing, duplicate or empty {label}")
    return clean(matches[0])


def detail(page, url):
    if "</html>" not in page or "</main>" not in page:
        raise ValueError("Incomplete listing page")
    canonical = field(page, r'<link rel="canonical" href="([^"]+)"', "canonical URL")
    if canonical.rstrip("/") != url:
        raise ValueError("Canonical URL does not match the requested centre")
    name = field(page, r"<h1\b[^>]*>(.*?)</h1>", "centre name")
    address = field(page, r"<strong>Physical Address</strong>\s*</p>\s*<p>(.*?)</p>", "address")
    phone = field(page, r'Phone:\s*<a href="tel:[^"]+"[^>]*>(.*?)</a>', "phone", optional=True)
    hours = field(page, r'<div class="details-box listing-hours">(.*?)</div>', "hours", optional=True)
    if hours:
        heading, _, hours = hours.partition("\n")
        if heading != "Opening Times" or not hours:
            raise ValueError("Changed opening times panel")
    elif "Opening Times" in page:
        raise ValueError("Unrecognised opening times panel")
    # Some DOC listings only publish a labelled hours paragraph in the body.
    paragraphs = re.findall(r'<div class="typography">(.*?)</div>', page, re.S)
    extra = [clean(p) for block in paragraphs for p in re.findall(r"<p>(.*?)</p>", block, re.S)
             if re.match(r"^(?:Opening )?Hours\s*:", clean(p), re.I)]
    return {"name": name, "address": address, "phone": phone,
            "opening_times": "\n".join(filter(None, [hours, *extra])) or None,
            "timezone": "Pacific/Auckland"}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("list", help="find visitor centre URLs by slug fragment")
    search.add_argument("query", nargs="?")
    get = sub.add_parser("get", help="read a centre using its exact listing slug")
    get.add_argument("slug")
    for cmd in (search, get):
        cmd.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if args.command == "list":
            url = MAPS + "1"
            records, total = directory(args.query)
            coverage = "Partial directory. Only URLs in the listing sitemap are searchable."
        else:
            if not re.fullmatch(SLUG, args.slug) or len(args.slug) > 200:
                raise InputError("Use an exact slug from list")
            url = LISTINGS + args.slug
            records = [detail(fetch(url), url)]
            total = 1
            coverage = "Listing fields only. Other hours or exceptions may appear in prose."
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
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        meta.update(total=total, returned=len(records), paging_complete=True,
                    data_date=None, freshness="unknown", coverage=coverage)
        if args.json:
            print(json.dumps(result_envelope(records, meta), ensure_ascii=False))
        else:
            print(f"{coverage} Showing {len(records)} of {total}. Update date unknown.")
            for row in records:
                if args.command == "list":
                    print(row["slug"], row["url"])
                else:
                    print(row["name"], row["address"], sep="\n")
                    print("Phone", row["phone"] or "unknown")
                    print("Opening times (Pacific/Auckland)", row["opening_times"] or "unknown", sep="\n")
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
