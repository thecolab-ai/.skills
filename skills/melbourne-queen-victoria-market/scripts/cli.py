#!/usr/bin/env python3
"""Find Queen Victoria Market trader profile IDs or read a stall location."""
import argparse
import html
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "qvm.com.au"
ROOT = "https://qvm.com.au/"
INDEX = ROOT + "sitemap_index.xml"
MAP = ROOT + "trader-sitemap.xml"
PROFILES = ROOT + "shops-stalls/"
# XML namespace only. No requests are sent to the schema host.
SITEMAP_NAMESPACE_LOCATION = "www.sitemaps.org/schemas/sitemap/0.9"
ID = re.compile("[a-z0-9]+(?:-[a-z0-9]+)*")
NOTE = ("URL search with limited profile title checks. Names may differ and unlisted traders are unknown. "
        "Modification times refer to pages. Locations may be outdated. Attendance and hours unknown.")


class InputError(Exception):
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


def key(text):
    return re.sub("[^a-z0-9]", "", plain(text))


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested page")
    return raw.decode("utf-8", "replace")


def stamp(text):
    if not text:
        raise ValueError("Missing trader modification date")
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if not value.tzinfo or value > datetime.now(timezone.utc):
        raise ValueError("Invalid or future modification date")
    return value


def sitemap(text, root, child):
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise ValueError("Unexpected sitemap declaration")
    tree = ET.fromstring(text)
    namespace, _, tag = tree.tag.partition("}")
    if namespace.partition("://")[::2] != ("{http", SITEMAP_NAMESPACE_LOCATION) or tag != root or not len(tree):
        raise ValueError("Missing or empty sitemap")
    if (tree.text or "").strip() or any((entry.tail or "").strip() for entry in tree):
        raise ValueError("Unexpected sitemap text")
    ns = namespace + "}"
    for entry in tree:
        if entry.tag != ns + child:
            raise ValueError("Changed sitemap entries")
        locations = entry.findall(ns + "loc")
        dates = entry.findall(ns + "lastmod")
        url = locations[0].text if len(locations) == 1 else None
        if child == "sitemap" and (not url or len(dates) > 1):
            raise ValueError("Invalid sitemap URL or date")
        yield url, dates[0].text if len(dates) == 1 else None


def directory():
    maps = [(url, updated) for url, updated in sitemap(fetch(INDEX), "sitemapindex", "sitemap")
            if re.search(r"/trader-sitemap", url)]
    if len(maps) != 1 or maps[0][0] != MAP:
        raise ValueError("Missing or split trader sitemap")
    newest = stamp(maps[0][1])
    rows, skipped, seen = {}, [], set()
    root_seen = False
    for pos, (url, updated) in enumerate(sitemap(fetch(MAP), "urlset", "url"), 1):
        if url == PROFILES:
            if root_seen or stamp(updated) != newest:
                raise ValueError("Inconsistent directory root")
            root_seen = True
            continue
        slug = (url or "").removeprefix(PROFILES).removesuffix("/")
        if not ID.fullmatch(slug) or url != PROFILES + slug + "/":
            skipped.append(f"Entry {pos}: invalid trader URL")
            continue
        try:
            modified = stamp(updated)
        except (ValueError, OverflowError):
            modified = None
        if modified is not None and modified > newest:
            raise ValueError("Inconsistent trader sitemap date")
        # A bad date does not make another occurrence of the ID unique.
        if slug in seen:
            if slug in rows:
                del rows[slug]
                skipped.append(f"{slug}: ambiguous trader URL")
            skipped.append(f"{slug}: duplicate entry {pos}")
            continue
        seen.add(slug)
        if modified is None:
            skipped.append(f"{slug}: invalid modification date")
            continue
        rows[slug] = dict(trader_id=slug, url=url, page_modified=updated)
    if not root_seen or not rows or (not skipped and max(stamp(r["page_modified"]) for r in rows.values()) != newest):
        raise ValueError("Incomplete or inconsistent trader sitemap")
    return rows, maps[0][1], skipped


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def profile(page, row):
    if not re.search(r"</html>\s*(?:<!--.*?-->\s*)*$", page, re.S) or "\ufffd" in page:
        raise ValueError("Incomplete profile")
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    dates = re.findall(r'property="article:modified_time" content="([^"]+)"', page)
    if canonical != row["url"] or (dates and (len(dates) != 1 or stamp(dates[0]) != stamp(row["page_modified"]))):
        raise ValueError("Profile disagrees with sitemap")
    article, = re.findall(r'<article class="single-trader [^"]+">(.*?)</article>', page, re.S)
    name, = re.findall(r'<h1 class="single-post__title">(.*?)</h1>', article, re.S)
    category, = re.findall(r'<span class="single-post__meta">(.*?)</span>', article, re.S)
    info, = re.findall(r'<ul class="single-trader__info-list [^"]+">(.*?)</ul>', article, re.S)
    markers = re.findall(r'<i class="fa fa-map-marker em"></i>\s*<span>(.*?)</span>', info, re.S)
    if len(markers) != info.count("fa-map-marker") or not clean(name) or not clean(category):
        raise ValueError("Changed location, name or category format")
    if any(re.search(r"<(?:del|s|strike)\b|<[^>]*\bline-through\b", part, re.I)
           for part in (name, category, *markers)):
        raise ValueError("Withdrawn trader details")
    lines = [clean(s) for marker in markers for s in re.split(r"<br\s*/?>", marker, flags=re.I) if clean(s)]
    return dict(row, name=clean(name), category=clean(category), location_lines=lines or None)


def title_matches(term, rows, skipped):
    # Branch names may be absent from the URL or abbreviated there.
    words = plain(term).split()
    if len(words) < 3:
        return []
    prefix = key(" ".join(words[:2]))
    candidates = [row for slug, row in rows.items() if key(slug).startswith(prefix)]
    if not prefix or len(candidates) > 3:
        return []
    matches = []
    for row in candidates:
        page = fetch(row["url"])
        try:
            trader = profile(page, row)
        except (ValueError, OverflowError):
            skipped.append(f"{row['trader_id']}: unverifiable profile")
            continue
        if key(term) in key(trader["name"]):
            matches.append(trader)
    return matches


def read(argv):
    meta = provenance(INDEX, "Queen Victoria Market Pty Ltd", licence="© Queen Victoria Market, all rights reserved")
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=["search", "stall"])
    parser.add_argument("term", help="part of the URL for search or exact trader ID for stall")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = args.term.strip()
        if not key(term) or (args.command == "stall" and not ID.fullmatch(term)):
            raise InputError("Supply URL words for search or the exact trader ID for stall")
        rows, latest, skipped = directory()
        meta.update(source_url=MAP, latest_data=latest, indexed=len(rows), paging_complete=not skipped,
                    note=NOTE, time_zone="Australia/Melbourne", index_url=INDEX)
        if args.command == "search":
            results = [r for slug, r in rows.items() if key(term) in key(slug)]
            if not results:
                results = title_matches(term, rows, skipped)
        elif term in rows:
            row = rows[term]
            meta.update(source_url=row["url"], latest_data=row["page_modified"], sitemap=MAP)
            results = [profile(fetch(row["url"]), row)]
        else:
            results = []
        meta.update(matched=len(results), returned=len(results), partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)
        if any("location_lines" in r and not r["location_lines"] for r in results):
            meta.update(partial=True, note=NOTE + " No dedicated location listed. Stall unknown.")
        if not results and skipped:
            raise ValueError("Cannot verify a match. Skipped " + ", ".join(skipped))
        if not results:
            raise InputError("No matching indexed URL. Try fewer words with search. Trader presence unknown.")
        return result_envelope(results, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Source unavailable: {exc}", meta, retry_after=getattr(exc, "retry_after", None))
    except (ValueError, TypeError, ET.ParseError, AttributeError, OverflowError) as exc:
        return error_envelope(6, f"Invalid market directory or profile: {exc}", meta)


def main(argv):
    data = read(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{meta['publisher']} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['matched']} matches in {meta['indexed']} profiles | Australia/Melbourne")
        print(meta["note"])
        if meta["skipped"]:
            print("Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        for row in data["results"]:
            print(f"{row['trader_id']} | {row['url']} | modified {row['page_modified']}")
            if "name" in row:
                print(row["name"], row["category"], *(row["location_lines"] or ["location unknown"]), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
