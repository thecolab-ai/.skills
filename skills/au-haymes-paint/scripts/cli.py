#!/usr/bin/env python3
"""Read Australian Haymes Paint store links and published local trading hours."""
import unicodedata
import argparse
from collections import Counter
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.haymespaint.com.au"
ROOT = "https://" + HOST + "/"
STORES = ROOT + "pages/stores/"
INDEX = ROOT + "sitemap.xml"
LINKS = ROOT + "sitemap_metaobject_pages_1.xml"
SITEMAP_NAMESPACE = "www.sitemaps.org/schemas/sitemap/0.9"
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
NOTE = ("Store-local time. No schedule date. Holiday labels may refer to other weeks. "
        "No open-now or product availability check.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={HOST}, timeout=12, max_bytes=2_000_000, same_page=True)


def sitemap(xml, tag, child):
    root = ET.fromstring(xml)
    ns, _, name = root.tag.partition("}")
    require(ns.removeprefix("{http://") == SITEMAP_NAMESPACE and name == tag and len(root),
            "Expected Haymes sitemap")
    ns += "}"
    for entry in root:
        locs = entry.findall(ns + "loc")
        url = entry.findtext(ns + "loc")
        if entry.tag != ns + child or len(locs) != 1 or len(locs[0]) or not url or not url.startswith(ROOT):
            require(tag == "urlset", "Changed sitemap index")
            yield "", None
            continue
        dates = entry.findall(ns + "lastmod")
        yield url, dates[0].text if len(dates) == 1 and not len(dates[0]) else None


def search(query):
    needle = "-".join(plain(query).split())
    if not re.fullmatch("[a-z0-9][a-z0-9-]*", needle):
        raise InputError("Use words or part of a store slug")
    maps = [url for url, _ in sitemap(fetch(INDEX), "sitemapindex", "sitemap") if "metaobject" in url]
    require(maps == [LINKS], "Directory sitemap changed or split")
    entries = list(sitemap(fetch(LINKS), "urlset", "url"))
    counts = Counter(url for url, _ in entries)
    stores, skipped, unknown = {}, [], []
    for pos, (url, modified) in enumerate(entries, 1):
        if url.startswith(ROOT + "pages/section/"):
            continue
        slug = url.removeprefix(STORES)
        if not re.fullmatch(r"[a-z0-9-]+", slug) or counts[url] != 1:
            skipped.append(pos)
            continue
        try:
            require(datetime.fromisoformat(modified or "").tzinfo, "Unknown link date")
        except ValueError:
            modified = None
            unknown.append(pos)
        stores[slug] = dict(slug=slug, url=url, sitemap_modified=modified)
    require(stores, "Empty store directory")
    rows = [r for slug, r in stores.items() if plain(needle) in plain(slug)]
    if not rows:
        require(not skipped, "Cannot verify a match in the incomplete directory")
        raise InputError("No matching store links. Try part of the suburb or shop name")
    note = "URL matches only. Sitemap dates do not confirm hours or that a store is still operating."
    if skipped or unknown:
        note += f" Partial directory. Skipped entries {skipped}. Unknown dates at {unknown}."
    return rows, dict(index_url=INDEX, store_links=len(stores), latest_data=None, note=note,
                      partial=bool(skipped or unknown), skipped_count=len(skipped),
                      skipped_positions=skipped, unknown_dates=unknown)


def field(block, key):
    values = re.findall(r'^\s*' + key + r':\s*"([^"\n]*)",?\s*$', block, re.M)
    require(len(values) == 1, "Missing or ambiguous " + key)
    return " ".join(html.unescape(values[0]).split())


def details(page, slug):
    require("</html>" in page and "\ufffd" not in page and
            page.count(f'<link rel="canonical" href="{STORES}{slug}">') == 1, "Incomplete or different store page")
    matches = re.findall(r'const matchedStore = \{(.*?)\n\s*\};', page, re.S)
    absent = page.count("const matchedStore = null;")
    if not matches and absent == 1:
        raise InputError("Store link not found. Try search")
    require(len(matches) == 1 and not absent, "Missing or ambiguous store")
    block = matches[0]
    name = field(block, "business_name")
    address = field(block, "address1")
    require(name and field(block, "slug") == slug, "Wrong store")
    require(re.search(r"\b(ACT|NSW|VIC|QLD|SA|TAS|WA|NT) [0-9]{4}(?:, Australia)?$", address),
            "Unrecognised address")
    collect = field(block, "isclickcollectstore")
    tags = field(block, "tags")
    require(collect in ("true", "false") and not ("Click & Collect Available" in tags and collect == "false"),
            "Conflicting collection data")
    hours = {}
    clock = r"(?:0?[1-9]|1[0-2]):[0-5][0-9]"
    for day in DAYS:
        line = field(block, day.lower())
        if not line:
            hours[day] = None
            continue
        require(re.fullmatch(rf"{day}: (Closed|{clock}(?: [AP]M)? [-–] {clock} [AP]M)( \(Holiday hours\))?", line),
                f"Unverified hours for {day}")
        hours[day] = line.removeprefix(day + ": ")
    return dict(name=name, address=address, tags=tags or None, click_collect_flag=collect == "true", hours=hours)


def render(doc):
    meta = doc["meta"]
    print(f"Haymes Paint • {meta['retrieved_at']} • {meta['source_url']}")
    print(f"{meta['total']} returned • {meta['note']}")
    for row in doc["results"]:
        if "slug" in row:
            print(row["slug"], row["url"], "sitemap modified", row["sitemap_modified"] or "unknown")
        else:
            print(row["name"], "•", row["address"])
            print("Store tags:", row["tags"] or "unknown", "• Click & Collect flag:", row["click_collect_flag"])
            for day, hours in row["hours"].items():
                print(day, hours or "unknown")


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["search", "hours"])
    parser.add_argument("value", help="Name fragment for search, exact store slug for hours")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    retry = None

    def metadata():
        return provenance(url, "Haymes Paint", licence="© Haymes Paint. No open licence stated.")

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            url = LINKS
            rows, info = search(args.value)
        else:
            if not re.fullmatch("[a-z0-9][a-z0-9-]{0,180}", args.value):
                raise InputError("Use an exact store slug from search")
            url = STORES + args.value
            rows = [details(fetch(url), args.value)]
            missing = [day for day, line in rows[0]["hours"].items() if line is None]
            note = NOTE + (" Partial hours. Unknown for " + ", ".join(missing) + "." if missing else "")
            info = dict(note=note, latest_data=None, timezone="store local", complete=not missing)
        doc = result_envelope(rows, dict(metadata(), **info, total=len(rows), paging_complete=True))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif exc.status == 404 and not exc.limited and url.startswith(STORES):
            code, message = 2, "Store link not found. Try search"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Store page unavailable: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ValueError, ET.ParseError) as exc:
        code, message = 6, f"Unexpected Haymes response: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        render(doc)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
